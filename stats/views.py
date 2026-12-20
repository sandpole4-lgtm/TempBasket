import csv
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from .analytics import report, scoreboard, summarize
from .demo import populate
from .forms import GameForm, LineForm, PlayerForm, Registration
from .models import Game, Line, Player, Team


def current_team(request):
    owner = request.user if request.user.is_authenticated else None
    return get_object_or_404(Team, owner=owner)


def register(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = Registration(request.POST if request.method == "POST" else None)
    if form.is_valid():
        with transaction.atomic():
            user = form.save()
            team = Team.objects.create(owner=user, name=form.cleaned_data["team_name"])
            if form.cleaned_data["sample"]:
                populate(team)
        login(request, user)
        return redirect("home")
    return render(request, "stats/register.html", {"form": form})


def overview(request):
    """Фильтры и вычисления одинаковы для четырёх страниц и выгрузки."""
    team = current_team(request)
    page = request.resolver_match.url_name
    games = team.games.prefetch_related("lines")
    months = {d.strftime("%Y-%m"): d for d in team.games.dates("date", "month", order="DESC")}
    month = request.GET.get("month", "")
    venue = request.GET.get("venue", "")
    if month in months:
        d = months[month]
        games = games.filter(date__year=d.year, date__month=d.month)
    else:
        month = ""
    if venue in Game.Venue.values:
        games = games.filter(venue=venue)
    else:
        venue = ""

    data = report(list(games), team.players.all())
    if page == "export":
        return export_csv(data["games"])
    data.update(team=team, months=months, month=month, venue=venue,
                query=urlencode({"month": month, "venue": venue}))
    if page == "compare":
        data.update(comparison(data["cards"], request.GET))
    return render(request, f"stats/{page}.html", data)


def comparison(cards, params):
    if len(cards) < 2:
        return {}
    choices = {str(c["player"].pk): c for c in cards}
    left = choices.get(params.get("left"), cards[0])
    right = choices.get(params.get("right"))
    if not right or left == right:
        right = next(c for c in cards if c != left)
    metrics = [("games", "Игр"), ("ppg", "Очки за игру"), ("rpg", "Подборы за игру"),
               ("apg", "Передачи за игру"), ("accuracy", "Точность с игры, %")]
    pairs = []
    for key, label in metrics:
        a, b = left[key], right[key]
        maximum = max(a or 0, b or 0, 1)
        pairs.append((label, a, b, round(100 * (a or 0) / maximum),
                      round(100 * (b or 0) / maximum)))
    return {"left": left, "right": right, "pairs": pairs}


def export_csv(games):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="temp-games.csv"'
    response.write("\ufeff")
    writer = csv.writer(response, delimiter=";")
    writer.writerow(["Дата", "Соперник", "Площадка", "Наши очки", "Очки соперника", "Итог"])
    for game in games:
        name = game.opponent
        if name.startswith(("=", "+", "-", "@")):
            name = "'" + name
        writer.writerow([game.date, name, game.get_venue_display(), game.score,
                         game.against, "Победа" if game.won else "Поражение"])
    return response


def detail(request, pk):
    team = current_team(request)
    game = get_object_or_404(team.games, pk=pk)
    rows = list(game.lines.select_related("player").order_by("player__number"))
    scoreboard(game, rows)
    return render(request, "stats/detail.html",
                  {"team": team, "game": game, "rows": rows, "totals": summarize(rows)})


@login_required
def edit_player(request, pk=None):
    team = current_team(request)
    player = get_object_or_404(team.players, pk=pk) if pk else Player(team=team)
    form = PlayerForm(request.POST if request.method == "POST" else None, instance=player)
    if form.is_valid():
        form.save()
        messages.success(request, "Состав обновлён.")
        return redirect("players")
    return render(request, "stats/player_form.html", {"team": team, "form": form})


def line_forms(team, game, post):
    # Нельзя подставить чужого игрока. Список строится на сервере.
    previous = {row.player_id: row for row in game.lines.all()} if game.pk else {}
    roster = team.players.filter(Q(active=True) | Q(pk__in=previous))
    result = []
    for player in roster:
        row = previous.get(player.pk)
        initial = {"played": True, **vars(row)} if row else {}
        form = LineForm(post, prefix=f"p{player.pk}", initial=initial)
        result.append((player, form))
    return result


@login_required
@require_http_methods(["GET", "POST"])
def edit_game(request, pk=None):
    team = current_team(request)
    game = get_object_or_404(team.games, pk=pk) if pk else Game(team=team)
    post = request.POST if request.method == "POST" else None
    form = GameForm(post, instance=game)
    forms = line_forms(team, game, post)

    if post is not None:
        valid_rows = [f.is_valid() for _, f in forms]
        if form.is_valid() and all(valid_rows):
            rows = []
            for player, row_form in forms:
                values = row_form.cleaned_data.copy()
                if values.pop("played"):
                    rows.append(Line(player=player, **values))
            score = sum(row.points for row in rows)
            if not rows:
                form.add_error(None, "Отметьте хотя бы одного участника.")
            elif score == game.against:
                form.add_error(None, "При ничьей внесите результат после овертайма.")
            elif score > 500:
                form.add_error(None, "Счёт команды не должен превышать 500 очков.")
            else:
                # Один протокол сохраняется целиком, в том числе при исправлении.
                with transaction.atomic():
                    game = form.save()
                    game.lines.all().delete()
                    for row in rows:
                        row.game = game
                        row.save()
                messages.success(request, "Протокол сохранён.")
                return redirect("detail", pk=game.pk)
    return render(request, "stats/game_form.html",
                  {"team": team, "form": form, "forms": forms, "game": game})


@login_required
@require_POST
def delete_game(request, pk):
    team = current_team(request)
    game = get_object_or_404(team.games, pk=pk)
    game.delete()
    messages.success(request, "Матч и его протокол удалены.")
    return redirect("games")
