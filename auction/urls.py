from django.urls import path

from .views import (
    auction_page,
    auction_state_api,
    mark_unsold,
    next_player,
    nominate_player,
    place_bid,
    sell_player,
    start_auction,
    welcome_print_page,
    welcome_page,
)

urlpatterns = [
    path('', welcome_page, name='welcome'),
    path('print/', welcome_print_page, name='welcome_print'),
    path('auction/', auction_page, name='auction'),
    path('auction/nominate/', nominate_player, name='nominate_player'),
    path('auction/start/', start_auction, name='start_auction'),
    path('auction/bid/', place_bid, name='place_bid'),
    path('auction/sell/', sell_player, name='sell_player'),
    path('auction/unsold/', mark_unsold, name='mark_unsold'),
    path('auction/next/', next_player, name='next_player'),
    path('auction/state/', auction_state_api, name='auction_state_api'),
]
