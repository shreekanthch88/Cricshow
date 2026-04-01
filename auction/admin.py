from django.contrib import admin
from django.db import transaction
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

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        previous_player = None
        if change and obj.pk:
            previous_player = Player.objects.select_related("team").get(pk=obj.pk)

        super().save_model(request, obj, form, change)

        if not previous_player:
            return

        previous_team = previous_player.team
        new_team = obj.team

        previous_amount = previous_player.sold_price if previous_player.status == Player.STATUS_SOLD else 0
        new_amount = obj.sold_price if obj.status == Player.STATUS_SOLD else 0

        if previous_team and previous_amount:
            previous_team.budget += previous_amount
            previous_team.save(update_fields=["budget"])

        if new_team and new_amount:
            refreshed_team = Team.objects.select_for_update().get(pk=new_team.pk)
            refreshed_team.budget -= new_amount
            refreshed_team.save(update_fields=["budget"])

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
