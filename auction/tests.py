from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.test.client import RequestFactory
from django.urls import reverse

from .admin import PlayerAdmin
from .models import AuctionState, Bid, Player, Team


class AuctionFlowTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.team_a = Team.objects.create(name="Team A", budget=100000)
        self.team_b = Team.objects.create(name="Team B", budget=100000)
        self.player = Player.objects.create(player_id=18, name="Virat Kohli", role="Batsman", base_price=50000)
        self.player_two = Player.objects.create(player_id=45, name="Rohit Sharma", role="Batsman", base_price=60000)

    def test_welcome_page_is_root(self):
        response = self.client.get(reverse("welcome"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Welcome to the team hub")
        self.assertContains(response, "Total players")
        self.assertContains(response, "All players")
        self.assertContains(response, "Virat Kohli")
        self.assertContains(response, reverse("welcome_print"))

    def test_welcome_page_shows_sold_and_unsold_lists(self):
        sold_player = Player.objects.create(
            name="Rohit Sharma",
            role="Batsman",
            base_price=40000,
            team=self.team_a,
            sold_price=45000,
            status=Player.STATUS_SOLD,
        )
        unsold_player = Player.objects.create(
            name="Jasprit Bumrah",
            role="Bowler",
            base_price=30000,
            status=Player.STATUS_UNSOLD,
        )

        response = self.client.get(reverse("welcome"))

        self.assertContains(response, "Sold players")
        self.assertContains(response, "Unsold players")
        self.assertContains(response, sold_player.name)
        self.assertContains(response, self.team_a.name)
        self.assertContains(response, unsold_player.name)

    def test_print_page_shows_separate_team_player_lists(self):
        sold_player = Player.objects.create(
            player_id=77,
            name="KL Rahul",
            role="Batsman",
            base_price=40000,
            team=self.team_a,
            sold_price=45000,
            status=Player.STATUS_SOLD,
        )

        response = self.client.get(reverse("welcome_print"))

        self.assertContains(response, "Team Player Lists")
        self.assertContains(response, "Player ID")
        self.assertContains(response, sold_player.name)
        self.assertContains(response, f"{self.team_a.name}</h3>")

    def test_print_page_shows_photo_column(self):
        response = self.client.get(reverse("welcome_print"))

        self.assertContains(response, "Photo")
        self.assertContains(response, "No photo")

    def test_print_page_shows_player_id_in_all_players_table(self):
        response = self.client.get(reverse("welcome_print"))

        self.assertContains(response, "Player ID")
        self.assertContains(response, str(self.player.player_id))

    def test_print_page_all_players_are_sorted_by_player_id(self):
        lower_id_player = Player.objects.create(
            player_id=7,
            name="Ajinkya Rahane",
            role="Batsman",
            base_price=35000,
        )

        response = self.client.get(reverse("welcome_print"))
        content = response.content.decode()

        self.assertLess(content.find(f"<td>{lower_id_player.player_id}</td>"), content.find(f"<td>{self.player.player_id}</td>"))

    def test_print_layout_page_opens(self):
        response = self.client.get(reverse("welcome_print"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Auction Summary")
        self.assertContains(response, "Virat Kohli")

    def test_auction_page_shows_player_id_box(self):
        response = self.client.get(reverse("auction"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'placeholder="Enter player ID"')
        self.assertContains(response, f"ID {self.player.player_id} - {self.player.name}")

    def test_player_admin_shows_id_in_list_display(self):
        player_admin = PlayerAdmin(Player, AdminSite())
        self.assertEqual(player_admin.fields[0], "player_id")
        self.assertIn("player_id", player_admin.list_display)
        self.assertIn("id", player_admin.list_display)

    def test_admin_changing_sold_player_team_updates_budgets(self):
        user = get_user_model().objects.create_superuser(
            username="admin",
            email="admin@example.com",
            password="testpass123",
        )
        sold_player = Player.objects.create(
            player_id=90,
            name="Hardik Pandya",
            role="All-rounder",
            base_price=50000,
            sold_price=60000,
            team=self.team_a,
            status=Player.STATUS_SOLD,
        )
        self.team_a.budget = 40000
        self.team_a.save(update_fields=["budget"])

        request = self.factory.post("/admin/auction/player/")
        request.user = user

        sold_player.team = self.team_b
        player_admin = PlayerAdmin(Player, AdminSite())
        player_admin.save_model(request, sold_player, form=None, change=True)

        self.team_a.refresh_from_db()
        self.team_b.refresh_from_db()
        sold_player.refresh_from_db()

        self.assertEqual(sold_player.team, self.team_b)
        self.assertEqual(self.team_a.budget, 100000)
        self.assertEqual(self.team_b.budget, 40000)

    def test_bid_and_sell_flow_updates_budget_and_player(self):
        self.client.post(reverse("nominate_player"), {"player_id": self.player.player_id})
        self.client.post(reverse("start_auction"))

        bid_response = self.client.post(
            reverse("place_bid"),
            {"team_id": self.team_a.id, "amount": 50000},
        )
        self.assertEqual(bid_response.status_code, 200)

        state = AuctionState.objects.get(pk=1)
        self.team_a.refresh_from_db()
        self.assertEqual(state.leading_team, self.team_a)
        self.assertEqual(state.current_bid, 50000)
        self.assertEqual(Bid.objects.count(), 1)
        self.assertEqual(self.team_a.budget, 50000)

        self.client.post(reverse("sell_player"))

        self.player.refresh_from_db()
        self.team_a.refresh_from_db()
        state.refresh_from_db()

        self.assertEqual(self.player.team, self.team_a)
        self.assertEqual(self.player.status, Player.STATUS_SOLD)
        self.assertEqual(self.team_a.budget, 50000)
        self.assertEqual(state.status, AuctionState.STATUS_SOLD)
        self.assertIsNone(state.current_player)
        self.assertEqual(state.current_bid, 0)

    def test_manual_bid_updates_current_bid_and_team(self):
        self.client.post(reverse("nominate_player"), {"player_id": self.player.player_id})
        self.client.post(reverse("start_auction"))

        bid_response = self.client.post(
            reverse("place_bid"),
            {"team_id": self.team_b.id, "amount": 70000},
        )

        self.assertEqual(bid_response.status_code, 200)
        self.assertJSONEqual(
            bid_response.content,
            {"ok": True},
        )

        state = AuctionState.objects.get(pk=1)
        self.assertEqual(state.current_bid, 70000)
        self.assertEqual(state.leading_team, self.team_b)
        self.assertEqual(Bid.objects.filter(player=self.player, team=self.team_b, amount=70000).count(), 1)
        self.team_b.refresh_from_db()
        self.assertEqual(self.team_b.budget, 30000)

    def test_next_player_loads_pending_player_without_affecting_sold_player(self):
        self.client.post(reverse("nominate_player"), {"player_id": self.player.player_id})
        self.client.post(reverse("start_auction"))
        self.client.post(reverse("place_bid"), {"team_id": self.team_a.id, "amount": 50000})
        self.client.post(reverse("sell_player"))

        self.client.post(reverse("next_player"))

        state = AuctionState.objects.get(pk=1)
        self.player.refresh_from_db()
        self.team_a.refresh_from_db()
        self.player_two.refresh_from_db()

        self.assertEqual(self.player.status, Player.STATUS_SOLD)
        self.assertEqual(self.player.team, self.team_a)
        self.assertEqual(self.team_a.budget, 50000)
        self.assertEqual(state.current_player, self.player_two)
        self.assertEqual(state.current_bid, self.player_two.base_price)
        self.assertIsNone(state.leading_team)

    def test_nominate_player_uses_manual_player_id_not_database_pk(self):
        response = self.client.post(reverse("nominate_player"), {"player_id": self.player.player_id})

        self.assertEqual(response.status_code, 302)
        state = AuctionState.objects.get(pk=1)
        self.assertEqual(state.current_player, self.player)

    def test_outbid_refunds_previous_team_budget(self):
        self.client.post(reverse("nominate_player"), {"player_id": self.player.player_id})
        self.client.post(reverse("start_auction"))

        self.client.post(reverse("place_bid"), {"team_id": self.team_a.id, "amount": 50000})
        self.client.post(reverse("place_bid"), {"team_id": self.team_b.id, "amount": 60000})

        self.team_a.refresh_from_db()
        self.team_b.refresh_from_db()
        state = AuctionState.objects.get(pk=1)

        self.assertEqual(self.team_a.budget, 100000)
        self.assertEqual(self.team_b.budget, 40000)
        self.assertEqual(state.leading_team, self.team_b)
        self.assertEqual(state.current_bid, 60000)

    def test_mark_unsold_refunds_leading_team_budget(self):
        self.client.post(reverse("nominate_player"), {"player_id": self.player.player_id})
        self.client.post(reverse("start_auction"))
        self.client.post(reverse("place_bid"), {"team_id": self.team_a.id, "amount": 50000})

        self.client.post(reverse("mark_unsold"))

        self.team_a.refresh_from_db()
        self.player.refresh_from_db()
        state = AuctionState.objects.get(pk=1)

        self.assertEqual(self.team_a.budget, 100000)
        self.assertEqual(self.player.status, Player.STATUS_UNSOLD)
        self.assertEqual(state.status, AuctionState.STATUS_UNSOLD)
        self.assertIsNone(state.current_player)
        self.assertEqual(state.current_bid, 0)

    def test_sold_player_cannot_be_nominated_again(self):
        self.client.post(reverse("nominate_player"), {"player_id": self.player.player_id})
        self.client.post(reverse("start_auction"))
        self.client.post(reverse("place_bid"), {"team_id": self.team_a.id, "amount": 50000})
        self.client.post(reverse("sell_player"))

        response = self.client.post(reverse("nominate_player"), {"player_id": self.player.player_id}, follow=True)

        state = AuctionState.objects.get(pk=1)
        messages_list = list(response.context["messages"])

        self.assertIsNone(state.current_player)
        self.assertTrue(any("already sold to Team A" in str(message) for message in messages_list))

    def test_unsold_player_can_be_nominated_again(self):
        self.client.post(reverse("nominate_player"), {"player_id": self.player.player_id})
        self.client.post(reverse("mark_unsold"))

        response = self.client.post(reverse("nominate_player"), {"player_id": self.player.player_id}, follow=True)

        self.player.refresh_from_db()
        state = AuctionState.objects.get(pk=1)
        messages_list = list(response.context["messages"])

        self.assertEqual(state.current_player, self.player)
        self.assertEqual(state.current_bid, self.player.base_price)
        self.assertTrue(any("is now on the auction board" in str(message) for message in messages_list))
