from django.db import models
from django.utils import timezone


class Team(models.Model):
    name = models.CharField(max_length=100)
    budget = models.IntegerField()
    photo = models.ImageField(upload_to="teams/", blank=True, null=True)

    def __str__(self):
        return f"{self.name} (Rs. {self.budget})"

class Player(models.Model):
    STATUS_PENDING = "pending"
    STATUS_SOLD = "sold"
    STATUS_UNSOLD = "unsold"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_SOLD, "Sold"),
        (STATUS_UNSOLD, "Unsold"),
    ]

    player_id = models.PositiveIntegerField(unique=True, null=True, blank=True)
    name = models.CharField(max_length=100)
    role = models.CharField(max_length=50)
    photo = models.ImageField(upload_to="players/", blank=True, null=True)
    base_price = models.IntegerField()
    sold_price = models.IntegerField(default=0)
    team = models.ForeignKey(Team, null=True, blank=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)

    def __str__(self):
        return self.name

class Bid(models.Model):
    player = models.ForeignKey(Player, on_delete=models.CASCADE)
    team = models.ForeignKey(Team, on_delete=models.CASCADE)
    amount = models.IntegerField()
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-timestamp"]

    def __str__(self):
        return f"{self.team.name} bid Rs. {self.amount} for {self.player.name}"


class AuctionState(models.Model):
    STATUS_WAITING = "waiting"
    STATUS_RUNNING = "running"
    STATUS_SOLD = "sold"
    STATUS_UNSOLD = "unsold"
    STATUS_CHOICES = [
        (STATUS_WAITING, "Waiting"),
        (STATUS_RUNNING, "Running"),
        (STATUS_SOLD, "Sold"),
        (STATUS_UNSOLD, "Unsold"),
    ]

    current_player = models.ForeignKey(
        Player,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="active_auctions",
    )
    current_bid = models.IntegerField(default=0)
    leading_team = models.ForeignKey(
        Team,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="leading_auctions",
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_WAITING)
    bid_increment = models.IntegerField(default=10000)
    timer_seconds = models.IntegerField(default=15)
    ends_at = models.DateTimeField(null=True, blank=True)
    message = models.CharField(max_length=255, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        player_name = self.current_player.name if self.current_player else "No player"
        return f"Auction: {player_name} ({self.status})"

    @property
    def time_left(self):
        if not self.ends_at or self.status != self.STATUS_RUNNING:
            return 0
        remaining = int((self.ends_at - timezone.now()).total_seconds())
        return max(remaining, 0)
