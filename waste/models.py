import re
import uuid

from django.conf import settings
from django.db import models


def canonical_category_key(name):
    """Group spelling variants of the same waste type into one key.

    'E-waste'/'E-Waste' -> 'ewaste', 'Metal'/'Metal / Aluminum' -> 'metal'.
    Used by the unique constraint so duplicate categories with conflicting
    rates can never be created again.
    """
    normalized = re.sub(r"[^a-z0-9]", "", (name or "").lower())
    if "metal" in normalized or "aluminium" in normalized or "aluminum" in normalized:
        return "metal"
    return normalized


class WasteCategory(models.Model):
    name = models.CharField(max_length=100, unique=True, verbose_name="Category Name")
    canonical_key = models.CharField(max_length=100, unique=True, editable=False)
    carbon_multiplier = models.FloatField(default=0.0, verbose_name="CO2 Saved per KG")
    points_multiplier = models.IntegerField(default=0,verbose_name="Points per KG")

    class Meta:
        verbose_name_plural ="Waste Categories"

    def save(self, *args, **kwargs):
        self.canonical_key = canonical_category_key(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

class PickupRequest(models.Model):
    STATUS_CHOICES = (
        ('PENDING', 'Pending'),
        ('ACCEPTED', 'Accepted'),
        ('COLLECTED', 'Collected'),
        ('CANCELLED', 'Cancelled'),
    )
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,related_name='pickup_requests',verbose_name="Normal User")
    recycler = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='collected_pickups',verbose_name="Assigned Recycler")
    category = models.ForeignKey(WasteCategory, on_delete=models.PROTECT,verbose_name="Waste Category")

    estimated_weight = models.FloatField(verbose_name="Estimated Weight (KG)")
    actual_weight = models.FloatField(null=True, blank=True,verbose_name="Actual Weight (Recycler Verified in KG)")
    pickup_address = models.TextField(verbose_name="Pickup Address")
    notes = models.TextField(blank=True, default="", verbose_name="Notes for the recycler")
    # When the customer wants the pickup. Both empty = flexible timing.
    SLOT_CHOICES = (
        ("MORNING", "Morning (9 AM - 12 PM)"),
        ("AFTERNOON", "Afternoon (12 - 3 PM)"),
        ("EVENING", "Evening (3 - 6 PM)"),
    )
    scheduled_date = models.DateField(null=True, blank=True, verbose_name="Scheduled Date")
    scheduled_slot = models.CharField(
        max_length=20, choices=SLOT_CHOICES, blank=True, default="",
        verbose_name="Scheduled Time Slot",
    )
    latitude = models.DecimalField(max_digits=9,decimal_places=6,null=True, blank=True,verbose_name="Latitude")
    longitude = models.DecimalField(max_digits=9,decimal_places=6,null=True, blank=True,verbose_name="Longitude")

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING',verbose_name="Request Status")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Pickup #{str(self.id)[:8]} - {self.user.email} ({self.status})"

class RecyclingHub(models.Model):
    """Physical drop-off / collection hub shown on the public map."""

    name = models.CharField(max_length=120, unique=True)
    address = models.CharField(max_length=255, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    accepted_categories = models.CharField(
        max_length=255, blank=True, help_text="Comma-separated, e.g. 'Plastic, Paper'"
    )
    opening_hours = models.CharField(max_length=120, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name
