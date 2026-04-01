from django.contrib import admin
from django.utils.html import format_html

from .models import AuctionState, Bid, Player, Team


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("name", "budget", "photo_preview")

    def photo_preview(self, obj):
        if obj.photo:
            return format_html('<img src="{}" width="50" height="50" style="object-fit: cover; border-radius: 50%;">', obj.photo.url)
        return "No photo"
    photo_preview.short_description = "Photo"


@admin.register(Player)
class PlayerAdmin(admin.ModelAdmin):
    list_display = ("player_id", "id", "name", "role", "base_price", "status", "team", "photo_preview")
    list_filter = ("status", "role")
    search_fields = ("player_id", "id", "name",)
    fields = ("player_id", "name", "role", "photo", "base_price", "sold_price", "team", "status")

    def photo_preview(self, obj):
        if obj.photo:
            return format_html('<img src="{}" width="50" height="50" style="object-fit: cover; border-radius: 50%;">', obj.photo.url)
        return "No photo"
    photo_preview.short_description = "Photo"


@admin.register(Bid)
class BidAdmin(admin.ModelAdmin):
    list_display = ("player", "team", "amount", "timestamp")
    list_filter = ("team",)


@admin.register(AuctionState)
class AuctionStateAdmin(admin.ModelAdmin):
    list_display = ("current_player", "leading_team", "current_bid", "status")
# Register your models here.
