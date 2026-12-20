from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import Client, SimpleTestCase, TestCase
from django.utils import timezone

from .analytics import average, summarize
from .models import Game, Line, Player, Team


class CalculationTests(SimpleTestCase):
    def test_points(self):
        self.assertEqual(Line(twos=2, threes=1, free=2).points, 9)

    def test_weighted_accuracy(self):
        rows = [Line(twos=1, shots=1), Line(twos=1, shots=9, free=8)]
        self.assertEqual(summarize(rows)["accuracy"], 20.0)

    def test_no_attempts(self):
        self.assertIsNone(summarize([Line(free=1)])["accuracy"])
        self.assertIsNone(average(0, 0))

    def test_zero_is_an_appearance(self):
        self.assertEqual(summarize([Line(free=6), Line()])["ppg"], 3.0)


class DemoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo")
        cls.team = Team.objects.get(owner=None)

    def test_seed_twice(self):
        call_command("seed_demo")
        self.assertEqual(Team.objects.count(), 1)
        self.assertEqual(Game.objects.count(), 12)
        self.assertEqual(Player.objects.count(), 8)

    def test_dashboard(self):
        r = self.client.get("/")
        self.assertEqual(r.context["wins"], 8)
        self.assertEqual(r.context["rate"], 66.7)
        self.assertEqual(r.context["accuracy"], 51.1)
        self.assertEqual(r.context["leaders"][0]["ppg"], 16.3)

    def test_filtered_export(self):
        query = {"month": "2026-11", "venue": "A"}
        r = self.client.get("/games/", query)
        self.assertEqual(r.context["count"], 2)
        self.assertEqual(r.context["wins"], 1)
        csv = self.client.get("/export/", query).content.decode("utf-8-sig")
        self.assertEqual(len(csv.splitlines()), 3)
        self.assertIn("Вектор", csv)
        self.assertNotIn("Шторм", csv)

    def test_compare_two_distinct_players(self):
        r = self.client.get("/compare/", {"left": "1", "right": "1"})
        self.assertNotEqual(r.context["left"], r.context["right"])
        self.assertEqual(len(r.context["pairs"]), 5)

    def test_guest_cannot_change(self):
        for url in ["/players/new/", "/games/new/", "/games/1/delete/"]:
            self.assertEqual(self.client.post(url).status_code, 302)
        self.assertEqual(Game.objects.count(), 12)

    def test_registration_with_sample_and_login(self):
        password = "TestOnly!60792"
        self.client.post("/register/", {"username": "trainer", "team_name": "Волга",
                         "password1": password, "password2": password, "sample": "on"})
        team = Team.objects.get(name="Волга")
        self.assertEqual(team.games.count(), 12)
        self.assertNotEqual(team, self.team)
        self.client.post("/logout/")
        self.assertContains(self.client.get("/"), "БК Север")
        self.client.post("/login/", {"username": "trainer", "password": password})
        self.assertContains(self.client.get("/"), "Волга")


class ProtocolTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("coach")
        self.team = Team.objects.create(owner=self.owner, name="Тест")
        self.player = Player.objects.create(team=self.team, name="Лев", number=4, role="PG")
        self.client.force_login(self.owner)
        self.prefix = f"p{self.player.pk}-"
        self.data = {"date": "2024-01-05", "opponent": "Атлас", "venue": "H", "against": 8,
                     self.prefix + "played": "on", self.prefix + "twos": 2,
                     self.prefix + "threes": 1, self.prefix + "free": 2, self.prefix + "shots": 5}

    def create_game(self):
        r = self.client.post("/games/new/", self.data)
        self.assertEqual(r.status_code, 302)
        return self.team.games.get()

    def test_empty_team(self):
        self.assertContains(self.client.get("/"), "Здесь появятся результаты")
        self.assertContains(self.client.get("/compare/"), "Нужны два игрока")

    def test_create_edit_delete(self):
        game = self.create_game()
        self.assertEqual(self.client.get("/").context["wins"], 1)
        self.data["against"] = 10
        self.client.post(f"/games/{game.pk}/edit/", self.data)
        self.assertEqual(game.lines.count(), 1)
        self.assertEqual(self.client.get("/").context["wins"], 0)
        url = f"/games/{game.pk}/delete/"
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.assertFalse(Line.objects.exists())
        self.assertFalse(Game.objects.exists())

    def test_inconsistent_shots(self):
        self.data[self.prefix + "shots"] = 2
        self.assertContains(self.client.post("/games/new/", self.data), "Попаданий больше")
        self.assertFalse(Game.objects.exists())

    def test_missing_participation(self):
        self.data.pop(self.prefix + "played")
        self.assertContains(self.client.post("/games/new/", self.data), "Отметьте участие")
        data = {k: v for k, v in self.data.items() if not k.startswith(self.prefix)}
        self.assertContains(self.client.post("/games/new/", data), "хотя бы одного")

    def test_tie(self):
        self.data["against"] = 9
        self.assertContains(self.client.post("/games/new/", self.data), "овертайма")
        self.assertFalse(Game.objects.exists())

    def test_future(self):
        self.data["date"] = timezone.localdate() + timedelta(days=1)
        self.assertContains(self.client.post("/games/new/", self.data), "сыгранный матч")

    def test_duplicate_game(self):
        self.create_game()
        self.data["opponent"] = "  АТЛАС "
        self.assertContains(self.client.post("/games/new/", self.data), "уже есть")
        self.assertEqual(Game.objects.count(), 1)

    def test_number_including_archive(self):
        self.player.active = False
        self.player.save()
        response = self.client.post("/players/new/", {"number": 4, "name": "Ким", "role": "C"})
        self.assertContains(response, "номер уже занят")

    def test_archive(self):
        game = self.create_game()
        self.client.post(f"/players/{self.player.pk}/edit/",
                         {"name": "Лев", "role": "PG", "number": 4})
        self.assertNotContains(self.client.get("/games/new/"), self.prefix + "twos")
        self.assertContains(self.client.get(f"/games/{game.pk}/edit/"), self.prefix + "twos")
        self.assertEqual(self.client.get("/").context["scored"], 9)

    def test_private_data(self):
        game = self.create_game()
        other = User.objects.create_user("other")
        Team.objects.create(owner=other, name="Маяк")
        self.client.force_login(other)
        self.assertNotContains(self.client.get("/"), "Атлас")
        for url in [f"/games/{game.pk}/", f"/games/{game.pk}/edit/",
                    f"/players/{self.player.pk}/edit/"]:
            self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(f"/games/{game.pk}/delete/").status_code, 404)
        self.assertNotIn("Атлас", self.client.get("/export/").content.decode())

    def test_rollback(self):
        game = self.create_game()
        self.data["against"] = 123
        with patch.object(Line, "save", side_effect=RuntimeError("test")):
            with self.assertRaises(RuntimeError):
                self.client.post(f"/games/{game.pk}/edit/", self.data)
        game.refresh_from_db()
        self.assertEqual(game.against, 8)
        self.assertEqual(game.lines.get().points, 9)

    def test_database_duplicate_line(self):
        game = self.create_game()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Line.objects.create(game=game, player=self.player)

    def test_csrf(self):
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.owner)
        self.assertEqual(browser.post("/games/new/", self.data).status_code, 403)

    def test_csv_quotes_formula(self):
        self.data["opponent"] = "=1+2"
        self.create_game()
        self.assertIn("'=1+2", self.client.get("/export/").content.decode())


class RealtimeUpdateTests(TestCase):
    """Обзор не кэширует прошлый расчёт: после записи сразу видны новые числа."""

    def setUp(self):
        self.owner = User.objects.create_user("livecoach")
        self.team = Team.objects.create(owner=self.owner, name="Пульс")
        self.player = Player.objects.create(team=self.team, name="Лев", number=4, role="PG")
        self.client.force_login(self.owner)
        self.prefix = f"p{self.player.pk}-"
        self.data = {"date": "2024-01-05", "opponent": "Атлас", "venue": "H", "against": 8,
                     self.prefix + "played": "on", self.prefix + "twos": 2,
                     self.prefix + "threes": 1, self.prefix + "free": 2, self.prefix + "shots": 5}

    def snapshot(self):
        page = self.client.get("/")
        return {
            "count": page.context["count"],
            "wins": page.context["wins"],
            "losses": page.context["losses"],
            "scored": page.context["scored"],
            "rate": page.context["rate"],
            "html": page.content.decode(),
        }

    def test_overview_follows_create_edit_delete_immediately(self):
        before = self.snapshot()
        self.assertEqual(before["count"], 0)
        self.assertIn("Здесь появятся результаты", before["html"])

        created = self.client.post("/games/new/", self.data)
        self.assertEqual(created.status_code, 302)
        after_create = self.snapshot()
        self.assertEqual(after_create["count"], 1)
        self.assertEqual(after_create["wins"], 1)
        self.assertEqual(after_create["losses"], 0)
        self.assertEqual(after_create["scored"], 9.0)
        self.assertEqual(after_create["rate"], 100.0)
        self.assertIn("9 : 8", after_create["html"])
        self.assertIn("Победа", after_create["html"])

        game = self.team.games.get()
        self.data["against"] = 10
        edited = self.client.post(f"/games/{game.pk}/edit/", self.data)
        self.assertEqual(edited.status_code, 302)
        after_edit = self.snapshot()
        self.assertEqual(after_edit["count"], 1)
        self.assertEqual(after_edit["wins"], 0)
        self.assertEqual(after_edit["losses"], 1)
        self.assertEqual(after_edit["rate"], 0.0)
        self.assertIn("9 : 10", after_edit["html"])
        self.assertIn("Поражение", after_edit["html"])
        self.assertNotEqual(
            (before["count"], before["wins"], before["scored"]),
            (after_edit["count"], after_edit["wins"], after_edit["scored"]),
        )

        self.client.post(f"/games/{game.pk}/delete/")
        after_delete = self.snapshot()
        self.assertEqual(after_delete["count"], 0)
        self.assertIn("Здесь появятся результаты", after_delete["html"])

    def test_protocol_form_exposes_live_score_hooks(self):
        page = self.client.get("/games/new/")
        self.assertContains(page, 'id="protocol"')
        self.assertContains(page, 'id="sum"')
        self.assertContains(page, 'class="pts"')
        self.assertContains(page, "stats/app.js")
        self.assertContains(page, 'aria-live="polite"')
