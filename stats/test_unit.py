"""Юнит-тесты функций Django-приложения Темп."""
from datetime import date, timedelta
from http import HTTPStatus

from django.contrib.auth.models import AnonymousUser, User
from django.http import Http404
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from .analytics import average, report, scoreboard, summarize
from .forms import GameForm, LineForm, PlayerForm
from .models import Game, Line, Player, Team
from .views import comparison, current_team, export_csv, line_forms


class ScoringFunctionTests(SimpleTestCase):
    def test_line_points_counts_twos_threes_and_frees(self):
        line = Line(twos=2, threes=1, free=2)
        self.assertEqual(line.points, 9)

    def test_average_returns_none_for_empty_sample(self):
        self.assertIsNone(average(12, 0))

    def test_average_rounds_to_one_decimal(self):
        self.assertEqual(average(49, 3), 16.3)

    def test_summarize_uses_total_shots_for_accuracy(self):
        rows = [Line(twos=1, shots=1), Line(twos=1, shots=9, free=8)]
        stats = summarize(rows)
        self.assertEqual(stats["made"], 2)
        self.assertEqual(stats["attempts"], 10)
        self.assertEqual(stats["accuracy"], 20.0)

    def test_summarize_without_attempts_has_no_accuracy(self):
        stats = summarize([Line(free=4)])
        self.assertIsNone(stats["accuracy"])
        self.assertEqual(stats["points"], 4)

    def test_scoreboard_marks_win_and_loss(self):
        win = scoreboard(Game(against=8), [Line(twos=2, threes=1, free=2)])
        loss = scoreboard(Game(against=10), [Line(twos=2, threes=1, free=2)])
        self.assertEqual(win.score, 9)
        self.assertTrue(win.won)
        self.assertFalse(loss.won)


class FormFunctionTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("formcoach")
        self.team = Team.objects.create(owner=self.owner, name="Форма")
        self.player = Player.objects.create(team=self.team, name="Лев", number=4, role="PG")

    def test_line_form_rejects_more_makes_than_shots(self):
        form = LineForm({
            "played": "on", "twos": 2, "threes": 1, "shots": 2,
            "free": 0, "rebounds": 0, "assists": 0,
        })
        self.assertFalse(form.is_valid())
        self.assertIn("Попаданий больше", str(form.errors))

    def test_line_form_rejects_stats_without_participation(self):
        form = LineForm({
            "twos": 1, "threes": 0, "shots": 1,
            "free": 0, "rebounds": 0, "assists": 0,
        })
        self.assertFalse(form.is_valid())
        self.assertIn("участие", str(form.errors))

    def test_line_form_accepts_zero_appearance(self):
        form = LineForm({
            "played": "on", "twos": 0, "threes": 0, "shots": 0,
            "free": 0, "rebounds": 0, "assists": 0,
        })
        self.assertTrue(form.is_valid())

    def test_game_form_rejects_future_date(self):
        game = Game(team=self.team)
        form = GameForm({
            "opponent": "Атлас",
            "date": timezone.localdate() + timedelta(days=1),
            "venue": "H",
            "against": 8,
        }, instance=game)
        self.assertFalse(form.is_valid())
        self.assertIn("сыгранный матч", str(form.errors))

    def test_player_form_rejects_taken_number_including_archive(self):
        self.player.active = False
        self.player.save()
        newcomer = Player(team=self.team)
        form = PlayerForm({"name": "Ким", "number": 4, "role": "C", "active": True}, instance=newcomer)
        self.assertFalse(form.is_valid())
        self.assertIn("номер уже занят", str(form.errors))


class ModelFunctionTests(TestCase):
    def setUp(self):
        self.team = Team.objects.create(owner=None, name="БК Север")
        self.player = Player.objects.create(team=self.team, name="Громов", number=4, role="PG")

    def test_game_save_normalizes_opponent_name(self):
        game = Game.objects.create(
            team=self.team, opponent="  Ат  лас ", venue="H",
            against=8, date=date(2026, 12, 1),
        )
        self.assertEqual(game.opponent, "Ат лас")
        self.assertEqual(game.opponent_key, "ат лас")

    def test_player_string_contains_number_and_name(self):
        self.assertEqual(str(self.player), "№4 · Громов")


class ViewFunctionTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.owner = User.objects.create_user("viewcoach")
        self.team = Team.objects.create(owner=self.owner, name="Вид")
        self.player = Player.objects.create(team=self.team, name="Лев", number=4, role="PG")
        self.other = Player.objects.create(team=self.team, name="Ким", number=9, role="C")
        self.guest_team = Team.objects.create(owner=None, name="БК Север")

    def test_current_team_returns_guest_team_for_anonymous_user(self):
        request = self.factory.get("/")
        request.user = AnonymousUser()
        self.assertEqual(current_team(request), self.guest_team)

    def test_current_team_returns_owner_team_for_logged_user(self):
        request = self.factory.get("/")
        request.user = self.owner
        self.assertEqual(current_team(request), self.team)

    def test_current_team_raises_404_if_user_has_no_team(self):
        stranger = User.objects.create_user("noteam")
        request = self.factory.get("/")
        request.user = stranger
        with self.assertRaises(Http404):
            current_team(request)

    def test_line_forms_builds_prefix_for_each_active_player(self):
        game = Game(team=self.team)
        rows = line_forms(self.team, game, post=None)
        prefixes = [form.prefix for _, form in rows]
        self.assertEqual(prefixes, [f"p{self.player.pk}", f"p{self.other.pk}"])

    def test_comparison_returns_empty_when_less_than_two_players(self):
        self.assertEqual(comparison([], {}), {})

    def test_comparison_picks_two_distinct_players(self):
        cards = [
            {"player": self.player, "games": 1, "ppg": 9, "rpg": 4, "apg": 7, "accuracy": 60},
            {"player": self.other, "games": 1, "ppg": 4, "rpg": 2, "apg": 1, "accuracy": 40},
        ]
        result = comparison(cards, {"left": str(self.player.pk), "right": str(self.player.pk)})
        self.assertEqual(result["left"]["player"], self.player)
        self.assertEqual(result["right"]["player"], self.other)
        self.assertEqual(len(result["pairs"]), 5)

    def test_export_csv_writes_header_and_protects_formula(self):
        game = Game(opponent="=1+2", against=8, venue="H", date=date(2026, 12, 1))
        game.score = 9
        game.won = True
        game.get_venue_display = lambda: "Дома"
        response = export_csv([game])
        content = response.content.decode("utf-8-sig")
        self.assertEqual(response["Content-Disposition"], 'attachment; filename="temp-games.csv"')
        self.assertIn("Дата;Соперник;Площадка", content)
        self.assertIn("'=1+2", content)
        self.assertIn("Победа", content)


class ReportFunctionTests(TestCase):
    def setUp(self):
        self.team = Team.objects.create(owner=None, name="Отчёт")
        self.gromov = Player.objects.create(team=self.team, name="Громов", number=4, role="PG")
        self.orlov = Player.objects.create(team=self.team, name="Орлов", number=7, role="SG")

    def _game(self, opponent, against, day, lines):
        game = Game.objects.create(
            team=self.team, opponent=opponent, against=against,
            venue="H", date=date(2026, 12, day),
        )
        for player, stats in lines:
            Line.objects.create(game=game, player=player, **stats)
        return game

    def test_report_counts_wins_and_leaders(self):
        win = self._game("Атлас", 8, 1, [
            (self.gromov, {"twos": 2, "threes": 1, "shots": 5, "free": 2}),
        ])
        loss = self._game("Шторм", 10, 2, [
            (self.orlov, {"twos": 1, "shots": 4}),
        ])
        data = report([loss, win], [self.gromov, self.orlov])
        self.assertEqual(data["count"], 2)
        self.assertEqual(data["wins"], 1)
        self.assertEqual(data["losses"], 1)
        self.assertEqual(data["rate"], 50.0)
        self.assertEqual(data["leaders"][0]["player"], self.gromov)
        self.assertEqual(data["leaders"][0]["ppg"], 9.0)

    def test_report_of_empty_team_has_no_averages(self):
        data = report([], [self.gromov])
        self.assertEqual(data["count"], 0)
        self.assertIsNone(data["rate"])
        self.assertIsNone(data["scored"])
        self.assertEqual(data["leaders"], [])


class DjangoRouteUnitTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("routecoach")
        self.team = Team.objects.create(owner=self.owner, name="Маршрут")
        Team.objects.create(owner=None, name="БК Север")

    def test_named_routes_resolve(self):
        self.assertEqual(reverse("home"), "/")
        self.assertEqual(reverse("games"), "/games/")
        self.assertEqual(reverse("new_game"), "/games/new/")
        self.assertEqual(reverse("detail", args=[3]), "/games/3/")

    def test_guest_can_open_home(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertContains(response, "БК Север")

    def test_guest_is_redirected_from_new_game(self):
        response = self.client.get(reverse("new_game"))
        self.assertEqual(response.status_code, HTTPStatus.FOUND)
        self.assertIn("/login/", response.url)

    def test_logged_user_can_open_new_game(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("new_game"))
        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertContains(response, "Новый матч")
