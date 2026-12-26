"""Regression tests for the Critical/Important security fixes."""
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APITestCase

from notifications.models import Notification
from rewards.models import TransactionHistory, UserWallet
from waste.models import PickupRequest, WasteCategory

User = get_user_model()
PASSWORD = "test-password-123"


def make_user(email, role="USER", verified=False, **kw):
    return User.objects.create_user(
        email=email,
        password=PASSWORD,
        first_name=kw.pop("first_name", "Test"),
        last_name=kw.pop("last_name", "User"),
        phone_number="01712345678",
        role=role,
        is_verified_recycler=verified,
        **kw,
    )


class EcoTrackAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.customer = make_user("karim@ecotrack.test", first_name="Karim")
        self.recycler = make_user(
            "recycler@example.com", role="RECYCLER", verified=True, first_name="Rahim"
        )
        self.recycler2 = make_user(
            "recycler2@example.com", role="RECYCLER", verified=True, first_name="Sakib"
        )
        self.unverified = make_user(
            "newrecycler@example.com", role="RECYCLER", verified=False
        )
        self.category = WasteCategory.objects.get(name="Plastic")
        self.pickup = PickupRequest.objects.create(
            user=self.customer,
            category=self.category,
            estimated_weight=5,
            pickup_address="House 1, Road 2, Dhanmondi, Dhaka",
            notes="Gate code 1234",
            latitude="23.746100",
            longitude="90.374200",
        )

    # C2 ------------------------------------------------------------------
    def test_public_leaderboard_has_no_private_fields(self):
        wallet, _ = UserWallet.objects.get_or_create(user=self.customer)
        wallet.total_points = 250
        wallet.save()
        res = self.client.get("/api/v1/rewards/leaderboard/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data), 1)
        entry = res.data[0]
        self.assertEqual(entry["name"], "Karim User")
        self.assertEqual(entry["total_points"], 250)
        self.assertEqual(entry["rank"], 1)
        for forbidden in ("email", "phone_number", "profile", "user_details"):
            self.assertNotIn(forbidden, entry)

    # C3 ------------------------------------------------------------------
    def test_owner_cannot_self_credit_via_patch(self):
        self.client.force_authenticate(self.customer)
        res = self.client.patch(
            f"/api/v1/pickups/{self.pickup.id}/",
            {"status": "COLLECTED", "actual_weight": 1000},
            format="json",
        )
        self.assertEqual(res.status_code, 200)  # read-only fields ignored
        self.pickup.refresh_from_db()
        self.assertEqual(self.pickup.status, "PENDING")
        self.assertIsNone(self.pickup.actual_weight)
        self.assertFalse(
            TransactionHistory.objects.filter(pickup_request=self.pickup).exists()
        )

    # C4 ------------------------------------------------------------------
    def test_recycler_cannot_edit_or_delete_pending_pickup(self):
        self.client.force_authenticate(self.recycler)
        res = self.client.patch(
            f"/api/v1/pickups/{self.pickup.id}/",
            {"pickup_address": "Hijacked"},
            format="json",
        )
        self.assertEqual(res.status_code, 403)
        res = self.client.delete(f"/api/v1/pickups/{self.pickup.id}/")
        self.assertEqual(res.status_code, 403)
        self.pickup.refresh_from_db()
        self.assertNotEqual(self.pickup.pickup_address, "Hijacked")

    def test_owner_can_edit_pending_but_not_delete_collected(self):
        self.client.force_authenticate(self.customer)
        res = self.client.patch(
            f"/api/v1/pickups/{self.pickup.id}/",
            {"estimated_weight": 7},
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        self.pickup.status = "COLLECTED"
        self.pickup.actual_weight = 7
        self.pickup.save()
        res = self.client.delete(f"/api/v1/pickups/{self.pickup.id}/")
        self.assertEqual(res.status_code, 403)
        self.assertTrue(PickupRequest.objects.filter(id=self.pickup.id).exists())

    # I11 -----------------------------------------------------------------
    def test_unverified_recycler_blocked_from_feed_and_accept(self):
        self.client.force_authenticate(self.unverified)
        res = self.client.get("/api/v1/pickups/")
        self.assertEqual(res.status_code, 200)
        results = res.data["results"] if isinstance(res.data, dict) else res.data
        self.assertEqual(results, [])
        res = self.client.post(f"/api/v1/pickups/{self.pickup.id}/accept/")
        self.assertEqual(res.status_code, 403)

    def test_pending_feed_masks_customer_private_data(self):
        self.client.force_authenticate(self.recycler)
        res = self.client.get("/api/v1/pickups/")
        results = res.data["results"] if isinstance(res.data, dict) else res.data
        self.assertEqual(len(results), 1)
        entry = results[0]
        self.assertNotIn("email", entry["user"])
        self.assertNotIn("phone_number", entry["user"])
        self.assertIsNone(entry["latitude"])
        self.assertIsNone(entry["longitude"])
        self.assertNotIn("Dhanmondi", entry["pickup_address"])
        self.assertEqual(entry["notes"], "")

    def test_registered_recycler_starts_unverified(self):
        res = self.client.post(
            "/api/v1/auth/users/",
            {
                "email": "hopeful@example.com",
                "password": PASSWORD,
                "re_password": PASSWORD,
                "first_name": "Hope",
                "last_name": "Ful",
                "phone_number": "01712345678",
                "role": "RECYCLER",
                "is_verified_recycler": True,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        user = User.objects.get(email="hopeful@example.com")
        self.assertFalse(user.is_verified_recycler)

    def test_short_password_rejected(self):
        res = self.client.post(
            "/api/v1/auth/users/",
            {
                "email": "short@example.com",
                "password": "abc123",
                "re_password": "abc123",
                "first_name": "Short",
                "last_name": "Pass",
                "role": "USER",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400)

    # I13 / I14 -------------------------------------------------------------
    def test_double_accept_second_gets_conflict(self):
        self.client.force_authenticate(self.recycler)
        res = self.client.post(f"/api/v1/pickups/{self.pickup.id}/accept/")
        self.assertEqual(res.status_code, 200)
        self.client.force_authenticate(self.recycler2)
        res = self.client.post(f"/api/v1/pickups/{self.pickup.id}/accept/")
        self.assertIn(res.status_code, (400, 403, 404, 409))
        self.pickup.refresh_from_db()
        self.assertEqual(self.pickup.recycler_id, self.recycler.id)

    def test_complete_validates_weight_and_credits_once(self):
        self.pickup.recycler = self.recycler
        self.pickup.status = "ACCEPTED"
        self.pickup.save()
        self.client.force_authenticate(self.recycler)
        for bad in ("not-a-number", 0, -5, 1001, None):
            res = self.client.post(
                f"/api/v1/pickups/{self.pickup.id}/complete/",
                {"actual_weight": bad},
                format="json",
            )
            self.assertEqual(res.status_code, 400, bad)
        res = self.client.post(
            f"/api/v1/pickups/{self.pickup.id}/complete/",
            {"actual_weight": 10},
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        wallet = UserWallet.objects.get(user=self.customer)
        self.assertEqual(wallet.current_points, 10 * self.category.points_multiplier)
        # Re-saving a collected pickup must not credit again.
        self.pickup.refresh_from_db()
        self.pickup.save()
        wallet.refresh_from_db()
        self.assertEqual(wallet.current_points, 10 * self.category.points_multiplier)
        self.assertEqual(
            TransactionHistory.objects.filter(
                pickup_request=self.pickup, transaction_type="EARNED"
            ).count(),
            1,
        )

    def test_cancel_accepted_pickup_notifies_recycler(self):
        self.pickup.recycler = self.recycler
        self.pickup.status = "ACCEPTED"
        self.pickup.save()
        self.client.force_authenticate(self.customer)
        res = self.client.post(f"/api/v1/pickups/{self.pickup.id}/cancel/")
        self.assertEqual(res.status_code, 200)
        self.pickup.refresh_from_db()
        self.assertEqual(self.pickup.status, "CANCELLED")
        self.assertTrue(
            Notification.objects.filter(
                user=self.recycler, notification_type="REQUEST_CANCELLED"
            ).exists()
        )

    # I12 -------------------------------------------------------------------
    def test_notifications_only_on_transition_and_read_only_api(self):
        self.pickup.recycler = self.recycler
        self.pickup.status = "ACCEPTED"
        self.pickup.save()
        count = Notification.objects.filter(
            user=self.customer, notification_type="REQUEST_ACCEPTED"
        ).count()
        self.assertEqual(count, 1)
        self.pickup.save()  # re-save, no transition
        self.assertEqual(
            Notification.objects.filter(
                user=self.customer, notification_type="REQUEST_ACCEPTED"
            ).count(),
            1,
        )
        self.client.force_authenticate(self.customer)
        res = self.client.post(
            "/api/v1/notifications/",
            {"title": "x", "message": "y", "notification_type": "NEW_MESSAGE"},
            format="json",
        )
        self.assertEqual(res.status_code, 405)
        notif = Notification.objects.get(user=self.customer)
        res = self.client.patch(f"/api/v1/notifications/{notif.id}/mark_as_read/")
        self.assertEqual(res.status_code, 200)
        notif.refresh_from_db()
        self.assertTrue(notif.is_read)

    # I9 --------------------------------------------------------------------
    def test_profile_auto_created_and_writable(self):
        self.assertTrue(hasattr(self.customer, "profile"))
        self.client.force_authenticate(self.customer)
        res = self.client.patch(
            "/api/v1/auth/users/me/",
            {"profile": {"address": "Mirpur, Dhaka", "latitude": "23.806900",
                          "longitude": "90.368700"}},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.customer.profile.refresh_from_db()
        self.assertEqual(self.customer.profile.address, "Mirpur, Dhaka")

    def test_profile_pic_upload_field_accepted(self):
        import io

        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", (2, 2), color=(5, 150, 105)).save(buffer, format="PNG")
        upload = io.BytesIO(buffer.getvalue())
        upload.name = "avatar.png"
        self.client.force_authenticate(self.customer)
        res = self.client.patch(
            "/api/v1/auth/users/me/",
            {"avatar": upload},
            format="multipart",
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.customer.profile.refresh_from_db()
        self.assertTrue(self.customer.profile.profile_pic.name)

    # I21 redeem --------------------------------------------------------------
    def test_redeem_points(self):
        wallet, _ = UserWallet.objects.get_or_create(user=self.customer)
        wallet.current_points = 300
        wallet.total_points = 300
        wallet.save()
        self.client.force_authenticate(self.customer)
        res = self.client.post("/api/v1/rewards/redeem/")
        self.assertEqual(res.status_code, 400)
        wallet.current_points = 1200
        wallet.save()
        res = self.client.post("/api/v1/rewards/redeem/")
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.data["redemption_code"].startswith("ECO-"))
        self.assertEqual(res.data["current_points"], 700)
        wallet.refresh_from_db()
        self.assertEqual(wallet.current_points, 700)
        self.assertTrue(
            TransactionHistory.objects.filter(
                wallet=wallet, transaction_type="REDEEMED"
            ).exists()
        )

    # I18 / I15 / I16 -----------------------------------------------------------
    def test_public_stats_and_newsletter(self):
        res = self.client.get("/api/v1/stats/")
        self.assertEqual(res.status_code, 200)
        for key in (
            "collected_pickups",
            "total_waste_kg",
            "co2_saved_kg",
            "green_points_issued",
            "registered_users",
            "recycling_hubs",
        ):
            self.assertIn(key, res.data)
        self.assertGreaterEqual(res.data["recycling_hubs"], 4)
        res = self.client.post(
            "/api/v1/newsletter/", {"email": "Sub@Example.com"}, format="json"
        )
        self.assertEqual(res.status_code, 201)
        res = self.client.post(
            "/api/v1/newsletter/", {"email": "sub@example.com"}, format="json"
        )
        self.assertEqual(res.status_code, 200)

    def test_categories_public_read_only(self):
        # Landing page shows categories + points rate before sign-up.
        res = self.client.get("/api/v1/waste-categories/")
        self.assertEqual(res.status_code, 200)
        results = res.data["results"] if isinstance(res.data, dict) else res.data
        self.assertGreaterEqual(len(results), 6)
        for row in results:
            self.assertEqual(
                set(row.keys()),
                {"id", "name", "carbon_multiplier", "points_multiplier"},
            )
        res = self.client.post(
            "/api/v1/waste-categories/",
            {"name": "Hacked", "carbon_multiplier": 1, "points_multiplier": 999},
            format="json",
        )
        self.assertIn(res.status_code, (401, 403, 405))

    def test_hubs_public_and_categories_seeded(self):
        res = self.client.get("/api/v1/hubs/")
        self.assertEqual(res.status_code, 200)
        results = res.data["results"] if isinstance(res.data, dict) else res.data
        self.assertGreaterEqual(len(results), 4)
        self.assertGreaterEqual(WasteCategory.objects.count(), 6)

    def test_pickup_list_is_paginated(self):
        self.client.force_authenticate(self.customer)
        res = self.client.get("/api/v1/pickups/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("results", res.data)
        self.assertIn("count", res.data)

    def test_schema_docs_not_public(self):
        res = self.client.get("/api/v1/schema/docs/")
        self.assertIn(res.status_code, (401, 403))
        res = self.client.get("/api/v1/schema/")
        self.assertIn(res.status_code, (401, 403))


class FixAllRoundTests(APITestCase):
    """Regression tests for the 2026-12-26 fix-all round."""

    def setUp(self):
        cache.clear()
        self.customer = make_user("fix-customer@ecotrack.test", first_name="Fix")
        self.recycler = make_user(
            "fix-recycler@ecotrack.test", role="RECYCLER", verified=True
        )
        self.category = WasteCategory.objects.get(name="Plastic")
        self.pickup = PickupRequest.objects.create(
            user=self.customer,
            category=self.category,
            estimated_weight=5,
            pickup_address="House 1, Dhaka",
        )

    def test_complete_locks_pickup_row_without_outer_join(self):
        # C1: select_for_update + select_related(nullable recycler) made
        # Postgres reject the query (live 500). The locking query must not
        # contain a JOIN. SQLite cannot reproduce the Postgres error, so
        # assert the query construction directly.
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        self.pickup.recycler = self.recycler
        self.pickup.status = "ACCEPTED"
        self.pickup.save()
        self.client.force_authenticate(self.recycler)
        with CaptureQueriesContext(connection) as ctx:
            res = self.client.post(
                f"/api/v1/pickups/{self.pickup.id}/complete/",
                {"actual_weight": 2},
                format="json",
            )
        self.assertEqual(res.status_code, 200)
        pickup_selects = [
            q["sql"]
            for q in ctx.captured_queries
            if "waste_pickuprequest" in q["sql"] and q["sql"].startswith("SELECT")
        ]
        self.assertTrue(pickup_selects)
        # First pickup SELECT is the locking fetch: no JOIN allowed.
        self.assertNotIn("JOIN", pickup_selects[0].upper())
        wallet = UserWallet.objects.get(user=self.customer)
        self.assertEqual(
            wallet.current_points, 2 * self.category.points_multiplier
        )

    def test_invalid_pickup_id_is_404_json_not_500(self):
        self.client.force_authenticate(self.recycler)
        for action in ("accept", "complete", "cancel"):
            res = self.client.post(
                f"/api/v1/pickups/not-a-uuid/{action}/",
                {"actual_weight": 1},
                format="json",
            )
            self.assertEqual(res.status_code, 404, action)
            self.assertIn("error", res.data)
        res = self.client.get("/api/v1/pickups/not-a-uuid/")
        self.assertEqual(res.status_code, 404)
        import uuid as _uuid

        res = self.client.post(f"/api/v1/pickups/{_uuid.uuid4()}/accept/")
        self.assertEqual(res.status_code, 404)

    def test_recycler_cannot_create_pickup(self):
        self.client.force_authenticate(self.recycler)
        res = self.client.post(
            "/api/v1/pickups/",
            {
                "category": self.category.id,
                "estimated_weight": 3,
                "pickup_address": "Somewhere",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 403)
        self.assertFalse(PickupRequest.objects.filter(user=self.recycler).exists())

    def test_owner_can_delete_cancelled_pickup(self):
        self.client.force_authenticate(self.customer)
        res = self.client.post(f"/api/v1/pickups/{self.pickup.id}/cancel/")
        self.assertEqual(res.status_code, 200)
        res = self.client.delete(f"/api/v1/pickups/{self.pickup.id}/")
        self.assertEqual(res.status_code, 204)
        self.assertFalse(PickupRequest.objects.filter(id=self.pickup.id).exists())

    def test_schedule_validation_and_round_trip(self):
        import datetime

        from django.utils import timezone

        self.client.force_authenticate(self.customer)
        tomorrow = (timezone.localdate() + datetime.timedelta(days=1)).isoformat()
        res = self.client.post(
            "/api/v1/pickups/",
            {
                "category": self.category.id,
                "estimated_weight": 3,
                "pickup_address": "House 9, Dhaka",
                "scheduled_date": tomorrow,
                "scheduled_slot": "MORNING",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["scheduled_date"], tomorrow)
        self.assertEqual(res.data["scheduled_slot"], "MORNING")
        # Past date rejected.
        yesterday = (timezone.localdate() - datetime.timedelta(days=1)).isoformat()
        res = self.client.post(
            "/api/v1/pickups/",
            {
                "category": self.category.id,
                "estimated_weight": 3,
                "pickup_address": "House 9, Dhaka",
                "scheduled_date": yesterday,
                "scheduled_slot": "MORNING",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400)
        # Date without slot rejected.
        res = self.client.post(
            "/api/v1/pickups/",
            {
                "category": self.category.id,
                "estimated_weight": 3,
                "pickup_address": "House 9, Dhaka",
                "scheduled_date": tomorrow,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 400)

    def test_chat_notifications_coalesce(self):
        from chat.models import ChatMessage

        self.pickup.recycler = self.recycler
        self.pickup.status = "ACCEPTED"
        self.pickup.save()
        for text in ("hello", "are you coming?", "gate is open"):
            ChatMessage.objects.create(
                pickup_request=self.pickup, sender=self.recycler, message=text
            )
        notes = Notification.objects.filter(
            user=self.customer, notification_type="NEW_MESSAGE"
        )
        self.assertEqual(notes.count(), 1)
        note = notes.first()
        self.assertEqual(note.count, 3)
        self.assertIn("3 new messages", note.message)
        self.assertIn("gate is open", note.message)

    def test_leaderboard_and_stats_exclude_example_accounts(self):
        qa = make_user("qa.bot@example.com", first_name="Qa")
        wallet, _ = UserWallet.objects.get_or_create(user=qa)
        wallet.total_points = 9999
        wallet.save()
        res = self.client.get("/api/v1/rewards/leaderboard/")
        self.assertEqual(res.status_code, 200)
        self.assertNotIn("Qa User", [e["name"] for e in res.data])
        res = self.client.get("/api/v1/stats/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["registered_users"], 2)  # customer+recycler

    def test_category_canonical_key_blocks_variants(self):
        from django.db import IntegrityError, transaction

        from waste.models import canonical_category_key

        self.assertEqual(canonical_category_key("E-waste"), "ewaste")
        self.assertEqual(canonical_category_key("E-Waste"), "ewaste")
        self.assertEqual(canonical_category_key("Metal / Aluminum"), "metal")
        self.assertEqual(canonical_category_key("Metal"), "metal")
        # Seeded E-Waste + Metal already exist; variants must be rejected.
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                WasteCategory.objects.create(
                    name="E-waste", points_multiplier=50, carbon_multiplier=3
                )


from django.test import TransactionTestCase as _TransactionTestCase


class CategoryDedupeMigrationTests(_TransactionTestCase):
    """I4: migration 0004 collapses duplicate categories, highest rate wins."""

    migrate_from = [("waste", "0003_recyclinghub_pickuprequest_notes_and_more")]
    migrate_to = [("waste", "0004_schedule_and_category_dedupe")]

    def test_dedupe_keeps_highest_rate_and_reassigns_pickups(self):
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor

        user = make_user("dedupe@ecotrack.test", first_name="D")
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        old_apps = executor.loader.project_state(self.migrate_from).apps
        OldCategory = old_apps.get_model("waste", "WasteCategory")
        OldPickup = old_apps.get_model("waste", "PickupRequest")
        # Live-DB duplicates: E-waste 50 vs seeded E-Waste 20,
        # Metal / Aluminum 40 vs seeded Metal 15.
        ewaste50 = OldCategory.objects.create(
            name="E-waste", points_multiplier=50, carbon_multiplier=3.0
        )
        metal40 = OldCategory.objects.create(
            name="Metal / Aluminum", points_multiplier=40, carbon_multiplier=2.0
        )
        seeded_ewaste = OldCategory.objects.get(name="E-Waste")
        pickup = OldPickup.objects.create(
            user_id=user.id,
            category=seeded_ewaste,
            estimated_weight=1,
            pickup_address="Dhaka",
        )

        executor.loader.build_graph()
        executor.migrate(self.migrate_to)
        new_apps = executor.loader.project_state(self.migrate_to).apps
        NewCategory = new_apps.get_model("waste", "WasteCategory")
        NewPickup = new_apps.get_model("waste", "PickupRequest")

        names = sorted(NewCategory.objects.values_list("name", flat=True))
        self.assertEqual(
            names,
            ["E-waste", "Glass", "Metal / Aluminum", "Organic", "Paper", "Plastic"],
        )
        self.assertEqual(NewCategory.objects.get(name="E-waste").points_multiplier, 50)
        self.assertEqual(
            NewCategory.objects.get(name="Metal / Aluminum").points_multiplier, 40
        )
        # Pickup that pointed at the deleted duplicate now points at keeper.
        self.assertEqual(NewPickup.objects.get(id=pickup.id).category_id, ewaste50.id)
        self.assertEqual(metal40.points_multiplier, 40)
