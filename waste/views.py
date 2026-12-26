import uuid

from django.db import transaction
from django.http import Http404
from django.db.models import Q
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import PickupRequest, RecyclingHub, WasteCategory
from .serializers import (
    MAX_WEIGHT_KG,
    PickupRequestSerializer,
    RecyclingHubSerializer,
    WasteCategorySerializer,
)


class WasteCategoryViewSet(viewsets.ReadOnlyModelViewSet):
    """Public read-only category list (name + multipliers only).

    The landing page shows what we collect and the points rate per kg
    before sign-up, so reads are public; writes stay admin-only because
    this is a ReadOnlyModelViewSet.
    """

    queryset = WasteCategory.objects.all().order_by("name")
    serializer_class = WasteCategorySerializer
    permission_classes = [permissions.AllowAny]


class RecyclingHubViewSet(viewsets.ReadOnlyModelViewSet):
    """Public list of recycling hubs for the map page."""

    queryset = RecyclingHub.objects.filter(is_active=True)
    serializer_class = RecyclingHubSerializer
    permission_classes = [permissions.AllowAny]


def _is_verified_recycler(user):
    return user.role == "RECYCLER" and user.is_verified_recycler


def _valid_uuid(value):
    try:
        return uuid.UUID(str(value))
    except (ValueError, AttributeError, TypeError):
        return None


_NOT_FOUND = {"error": "Pickup request not found."}


class PickupRequestViewSet(viewsets.ModelViewSet):
    """
    Pickup lifecycle. Customers manage their own requests; verified
    recyclers see the pending feed plus their assigned jobs. Generic
    update/delete is owner-only and pending-only; status transitions go
    through accept / complete / cancel.
    """

    serializer_class = PickupRequestSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ["status", "category"]
    ordering_fields = ["created_at", "estimated_weight"]

    def get_queryset(self):
        user = self.request.user
        if getattr(self, "swagger_fake_view", False) or not user.is_authenticated:
            return PickupRequest.objects.none()
        base = PickupRequest.objects.select_related(
            "user", "user__profile", "recycler", "recycler__profile", "category"
        )
        if user.is_staff:
            return base.all()
        if user.role == "RECYCLER":
            if not user.is_verified_recycler:
                # Unverified recyclers only ever see jobs assigned to them
                # (normally none) — never the customer feed.
                return base.filter(recycler=user)
            if self.detail:
                return base.filter(
                    Q(recycler=user) | Q(status="PENDING", recycler__isnull=True)
                )
            if self.request.query_params.get("dashboard") == "true":
                return base.filter(Q(recycler=user) | Q(status="PENDING"))
            if self.request.query_params.get("chat") == "true":
                return base.filter(
                    recycler=user, status__in=["ACCEPTED", "COLLECTED"]
                )
            return base.filter(status="PENDING", recycler__isnull=True)
        return base.filter(user=user)

    def get_object(self):
        # A malformed (non-UUID) id is a 404, never a 500 from the ORM
        # trying to cast it.
        try:
            uuid.UUID(str(self.kwargs.get(self.lookup_field)))
        except (ValueError, AttributeError, TypeError):
            raise Http404("Pickup request not found.")
        return super().get_object()

    def create(self, request, *args, **kwargs):
        if request.user.role == "RECYCLER":
            return Response(
                {"error": "Recyclers cannot create pickup requests. "
                          "Use a customer account to schedule a pickup."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user, status="PENDING")

    # -- generic write restrictions --------------------------------------
    def update(self, request, *args, **kwargs):
        pickup = self.get_object()
        if pickup.user_id != request.user.id or pickup.status != "PENDING":
            return Response(
                {"error": "Only the owner can edit a pending pickup request."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        kwargs["partial"] = True
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        pickup = self.get_object()
        if pickup.user_id != request.user.id or pickup.status not in (
            "PENDING",
            "CANCELLED",
        ):
            return Response(
                {
                    "error": "Only the owner can delete a pending or cancelled "
                    "pickup. Use cancel for accepted pickups."
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        return super().destroy(request, *args, **kwargs)

    # -- lifecycle actions -------------------------------------------------
    @action(detail=True, methods=["post"], url_path="accept")
    def accept_pickup(self, request, pk=None):
        if not _is_verified_recycler(request.user):
            return Response(
                {"error": "Only verified recyclers can accept pickup requests."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if _valid_uuid(pk) is None:
            return Response(_NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        with transaction.atomic():
            pickup = (
                PickupRequest.objects.select_for_update()
                .filter(pk=pk)
                .first()
            )
            if pickup is None:
                return Response(
                    {"error": "Pickup request not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            if pickup.status != "PENDING" or pickup.recycler_id is not None:
                return Response(
                    {"error": "This pickup has already been taken."},
                    status=status.HTTP_409_CONFLICT,
                )
            pickup.recycler = request.user
            pickup.status = "ACCEPTED"
            pickup.save(update_fields=["recycler", "status", "updated_at"])
        return Response(
            {"message": "Pickup request accepted successfully."},
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="complete")
    def complete_pickup(self, request, pk=None):
        raw_weight = request.data.get("actual_weight")
        try:
            actual_weight = float(raw_weight)
        except (TypeError, ValueError):
            return Response(
                {"error": "Actual weight must be a number."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if actual_weight <= 0 or actual_weight > MAX_WEIGHT_KG:
            return Response(
                {
                    "error": f"Actual weight must be greater than 0 and at most {MAX_WEIGHT_KG} kg."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        if _valid_uuid(pk) is None:
            return Response(_NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        with transaction.atomic():
            # Lock ONLY the pickup row. select_related() on the nullable
            # recycler FK makes Postgres emit LEFT OUTER JOIN ... FOR UPDATE,
            # which Postgres rejects ("FOR UPDATE cannot be applied to the
            # nullable side of an outer join") — that was the live 500 on
            # complete. Related rows load lazily inside the transaction.
            pickup = (
                PickupRequest.objects.select_for_update()
                .filter(pk=pk)
                .first()
            )
            if pickup is None:
                return Response(
                    {"error": "Pickup request not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            if request.user.role != "RECYCLER" or pickup.recycler_id != request.user.id:
                return Response(
                    {"error": "Only the assigned recycler can complete this pickup."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if pickup.status != "ACCEPTED":
                return Response(
                    {"error": "Only accepted pickup requests can be completed."},
                    status=status.HTTP_409_CONFLICT,
                )
            pickup.actual_weight = actual_weight
            pickup.status = "COLLECTED"
            pickup.save(update_fields=["actual_weight", "status", "updated_at"])
        serializer = self.get_serializer(pickup)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel_pickup(self, request, pk=None):
        if _valid_uuid(pk) is None:
            return Response(_NOT_FOUND, status=status.HTTP_404_NOT_FOUND)
        with transaction.atomic():
            pickup = (
                PickupRequest.objects.select_for_update().filter(pk=pk).first()
            )
            if pickup is None:
                return Response(
                    {"error": "Pickup request not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            if pickup.user_id != request.user.id:
                return Response(
                    {"error": "Only the owner can cancel this pickup."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if pickup.status not in ("PENDING", "ACCEPTED"):
                return Response(
                    {"error": f"A {pickup.status.lower()} pickup cannot be cancelled."},
                    status=status.HTTP_409_CONFLICT,
                )
            pickup.status = "CANCELLED"
            pickup.save(update_fields=["status", "updated_at"])
        serializer = self.get_serializer(pickup)
        return Response(serializer.data, status=status.HTTP_200_OK)
