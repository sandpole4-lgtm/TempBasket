from django.contrib.auth import views as auth
from django.urls import path

from . import views

urlpatterns = [
    path("", views.overview, name="home"),
    path("games/", views.overview, name="games"),
    path("players/", views.overview, name="players"),
    path("compare/", views.overview, name="compare"),
    path("export/", views.overview, name="export"),
    path("games/new/", views.edit_game, name="new_game"),
    path("games/<int:pk>/", views.detail, name="detail"),
    path("games/<int:pk>/edit/", views.edit_game, name="edit_game"),
    path("games/<int:pk>/delete/", views.delete_game, name="delete_game"),
    path("players/new/", views.edit_player, name="new_player"),
    path("players/<int:pk>/edit/", views.edit_player, name="edit_player"),
    path("register/", views.register, name="register"),
    path("login/", auth.LoginView.as_view(template_name="stats/login.html"), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
]
