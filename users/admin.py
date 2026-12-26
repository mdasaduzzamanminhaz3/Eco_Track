from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import CustomUser, UserProfile


@admin.action(description="Approve selected recyclers")
def approve_recyclers(modeladmin, request, queryset):
    updated = queryset.filter(role="RECYCLER").update(is_verified_recycler=True)
    modeladmin.message_user(request, f"{updated} recycler(s) approved.")


@admin.action(description="Revoke recycler approval")
def revoke_recyclers(modeladmin, request, queryset):
    updated = queryset.update(is_verified_recycler=False)
    modeladmin.message_user(request, f"{updated} user(s) had recycler approval revoked.")


class CustomUserAdmin(UserAdmin):
    list_display = (
        "email",
        "first_name",
        "last_name",
        "role",
        "is_verified_recycler",
        "is_staff",
        "is_active",
    )
    list_filter = ("role", "is_verified_recycler", "is_staff", "is_active")
    search_fields = ("email", "first_name", "last_name", "phone_number")
    ordering = ("email",)
    readonly_fields = ("last_login", "date_joined")
    actions = [approve_recyclers, revoke_recyclers]

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (
            "Personal Info",
            {"fields": ("first_name", "last_name", "phone_number", "role", "is_verified_recycler")},
        ),
        (
            "Permissions",
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "first_name",
                    "last_name",
                    "phone_number",
                    "role",
                    "is_verified_recycler",
                    "password",
                    "is_active",
                ),
            },
        ),
    )


admin.site.register(CustomUser, CustomUserAdmin)
admin.site.register(UserProfile)
