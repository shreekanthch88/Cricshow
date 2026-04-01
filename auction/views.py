from django.contrib import messages
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .models import AuctionState, Bid, Player, Team


def get_auction_state():
    state, _ = AuctionState.objects.get_or_create(pk=1)
    return state


def get_locked_auction_state():
    state, _ = AuctionState.objects.select_for_update().get_or_create(pk=1)
    return state

def build_welcome_team_cards():
    teams = Team.objects.all().order_by("name")
    team_cards = []
    for team in teams:
        team_players = Player.objects.filter(team=team).order_by("name")
        team_cards.append(
            {
                "name": team.name,
                "budget": team.budget,
                "photo": team.photo,
                "player_count": team_players.count(),
                "players": team_players,
                "preview_players": team_players[:5],
            }
        )
    return teams, team_cards


def build_welcome_context():
    teams, team_cards = build_welcome_team_cards()
    players = Player.objects.select_related("team").order_by("name")
    total_players = players.count()
    pending_count = players.filter(status=Player.STATUS_PENDING).count()
    sold_count = players.filter(status=Player.STATUS_SOLD).count()
    unsold_count = players.filter(status=Player.STATUS_UNSOLD).count()
    sold_players = players.filter(status=Player.STATUS_SOLD)
    unsold_players = players.filter(status=Player.STATUS_UNSOLD)
    state = get_auction_state()
    state.refresh_from_db()

    return {
        "team_cards": team_cards,
        "team_count": teams.count(),
        "total_players": total_players,
        "pending_count": pending_count,
        "sold_count": sold_count,
        "unsold_count": unsold_count,
        "sold_players": sold_players,
        "unsold_players": unsold_players,
        "all_players": players,
        "current_player": state.current_player,
        "auction_status": state.status,
    }


def welcome_page(request):
    return render(request, "welcome.html", build_welcome_context())


def welcome_print_page(request):
    return render(request, "welcome_print.html", build_welcome_context())


def auction_page(request):
    state = get_auction_state()
    state.refresh_from_db()
    teams = Team.objects.all().order_by("name")
    available_players = Player.objects.filter(status=Player.STATUS_PENDING).order_by("name")
    bid_history = []
    if state.current_player:
        bid_history = Bid.objects.filter(player=state.current_player).select_related("team")[:8]

    return render(
        request,
        "auction.html",
        {
            "state": state,
            "teams": teams,
            "available_players": available_players,
            "bid_history": bid_history,
        },
    )


def _assign_player_to_state(state, player):
    state.current_player = player
    state.current_bid = player.base_price
    state.leading_team = None
    state.status = AuctionState.STATUS_WAITING
    state.ends_at = None
    state.message = f"{player.name} is ready for bidding at Rs. {player.base_price}."
    state.save()


def _sell_player(state):
    player = state.current_player
    if not player or not state.leading_team:
        return

    winning_team = state.leading_team
    winning_bid = state.current_bid

    player.team = state.leading_team
    player.sold_price = state.current_bid
    player.status = Player.STATUS_SOLD
    player.save(update_fields=["team", "sold_price", "status"])

    state.current_player = None
    state.current_bid = 0
    state.leading_team = None
    state.status = AuctionState.STATUS_SOLD
    state.ends_at = None
    state.message = f"{player.name} sold to {winning_team.name} for Rs. {winning_bid}."
    state.save()


def _mark_unsold(state):
    player = state.current_player
    if not player:
        return

    if state.leading_team:
        state.leading_team.budget += state.current_bid
        state.leading_team.save(update_fields=["budget"])

    player.team = None
    player.sold_price = 0
    player.status = Player.STATUS_UNSOLD
    player.save(update_fields=["team", "sold_price", "status"])

    state.status = AuctionState.STATUS_UNSOLD
    state.current_player = None
    state.current_bid = 0
    state.leading_team = None
    state.ends_at = None
    state.message = f"{player.name} remained unsold."
    state.save()


@require_POST
def nominate_player(request):
    state = get_auction_state()
    if state.status == AuctionState.STATUS_RUNNING:
        messages.error(request, "Finish the current auction before selecting the next player.")
        return redirect("auction")

    submitted_player_id = request.POST.get("player_id")
    player = get_object_or_404(Player, player_id=submitted_player_id)
    if player.status == Player.STATUS_SOLD:
        team_name = player.team.name if player.team else "another team"
        messages.error(request, f"{player.name} is already sold to {team_name}.")
        return redirect("auction")
    if player.status == Player.STATUS_UNSOLD:
        messages.error(request, f"{player.name} is already marked unsold and cannot be nominated again.")
        return redirect("auction")

    _assign_player_to_state(state, player)
    messages.success(request, f"{player.name} is now on the auction board.")
    return redirect("auction")


@require_POST
def start_auction(request):
    with transaction.atomic():
        state = get_locked_auction_state()
        state.refresh_from_db()

        if not state.current_player:
            messages.error(request, "Choose a player before starting the auction.")
            return redirect("auction")

        state.status = AuctionState.STATUS_RUNNING
        state.current_bid = max(state.current_bid, state.current_player.base_price)
        state.message = f"Bidding live for {state.current_player.name}."
        state.save()

    messages.success(request, "Auction started.")
    return redirect("auction")


@require_POST
def place_bid(request):
    team = get_object_or_404(Team, pk=request.POST.get("team_id"))
    raw_amount = request.POST.get("amount")

    with transaction.atomic():
        get_locked_auction_state()
        state = AuctionState.objects.select_for_update().select_related(
            "current_player",
            "leading_team",
        ).get(pk=1)
        state.refresh_from_db()

        if state.status != AuctionState.STATUS_RUNNING or not state.current_player:
            return JsonResponse({"ok": False, "error": "Auction is not running."}, status=400)

        if raw_amount:
            try:
                next_amount = int(raw_amount)
            except (TypeError, ValueError):
                return JsonResponse({"ok": False, "error": "Enter a valid bid amount."}, status=400)
        else:
            next_amount = (
                state.current_player.base_price
                if state.leading_team is None and state.current_bid <= 0
                else state.current_bid + state.bid_increment
            )
            if state.leading_team is None and state.current_bid == state.current_player.base_price:
                next_amount = state.current_bid

        minimum_amount = (
            state.current_player.base_price
            if state.leading_team is None
            else state.current_bid + 1
        )
        if next_amount < minimum_amount:
            return JsonResponse(
                {
                    "ok": False,
                    "error": f"Bid must be at least Rs. {minimum_amount}.",
                },
                status=400,
            )

        if team.budget < next_amount:
            return JsonResponse(
                {"ok": False, "error": f"{team.name} does not have enough budget."},
                status=400,
            )

        if state.leading_team_id == team.id:
            return JsonResponse(
                {"ok": False, "error": f"{team.name} already has the highest bid."},
                status=400,
            )

        previous_team = state.leading_team
        previous_bid_amount = state.current_bid if previous_team else 0
        if previous_team:
            previous_team.budget += previous_bid_amount
            previous_team.save(update_fields=["budget"])

        team.budget -= next_amount
        team.save(update_fields=["budget"])

        state.current_bid = next_amount
        state.leading_team = team
        state.message = f"{team.name} leads the bid at Rs. {next_amount}."
        state.save()

        Bid.objects.create(player=state.current_player, team=team, amount=next_amount)

    return JsonResponse({"ok": True})


@require_POST
def sell_player(request):
    with transaction.atomic():
        get_locked_auction_state()
        state = AuctionState.objects.select_for_update().select_related(
            "current_player",
            "leading_team",
        ).get(pk=1)
        if not state.current_player or not state.leading_team:
            messages.error(request, "A winning bid is required before selling a player.")
            return redirect("auction")
        _sell_player(state)

    messages.success(request, "Player sold successfully.")
    return redirect("auction")


@require_POST
def mark_unsold(request):
    with transaction.atomic():
        get_locked_auction_state()
        state = AuctionState.objects.select_for_update().select_related("current_player").get(pk=1)
        if not state.current_player:
            messages.error(request, "No player is currently selected.")
            return redirect("auction")
        _mark_unsold(state)

    messages.success(request, "Player marked as unsold.")
    return redirect("auction")


@require_POST
def next_player(request):
    with transaction.atomic():
        state = get_locked_auction_state()
        next_pending = Player.objects.filter(status=Player.STATUS_PENDING).exclude(
            pk=state.current_player_id
        ).order_by("name").first()

        if not next_pending:
            state.current_player = None
            state.current_bid = 0
            state.leading_team = None
            state.status = AuctionState.STATUS_WAITING
            state.ends_at = None
            state.message = "No pending players left in the auction pool."
            state.save()
            messages.info(request, "No more pending players are available.")
            return redirect("auction")

        _assign_player_to_state(state, next_pending)

    messages.success(request, f"{next_pending.name} is ready as the next player.")
    return redirect("auction")


@require_GET
def auction_state_api(request):
    state = get_auction_state()
    state.refresh_from_db()
    history = []
    if state.current_player:
        history = [
            {
                "team": bid.team.name,
                "amount": bid.amount,
                "timestamp": timezone.localtime(bid.timestamp).strftime("%H:%M:%S"),
            }
            for bid in Bid.objects.filter(player=state.current_player).select_related("team")[:8]
        ]

    return JsonResponse(
        {
            "status": state.status,
            "message": state.message,
            "current_player": state.current_player.name if state.current_player else None,
            "player_role": state.current_player.role if state.current_player else "",
            "player_photo_url": state.current_player.photo.url if state.current_player and state.current_player.photo else "",
                "base_price": state.current_player.base_price if state.current_player else 0,
                "current_bid": state.current_bid,
                "leading_team": state.leading_team.name if state.leading_team else "No bids yet",
                "leading_team_photo_url": state.leading_team.photo.url if state.leading_team and state.leading_team.photo else "",
                "bid_increment": state.bid_increment,
                "history": history,
            "teams": [
                {
                    "id": team.id,
                    "name": team.name,
                    "budget": team.budget,
                    "photo_url": team.photo.url if team.photo else "",
                }
                for team in Team.objects.all().order_by("name")
            ],
        }
    )
