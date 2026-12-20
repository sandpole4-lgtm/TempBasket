from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone

from .models import Game, Player


class Registration(UserCreationForm):
    team_name = forms.CharField(label="Название команды", max_length=50)
    sample = forms.BooleanField(label="Добавить 8 игроков и 12 учебных матчей",
                                required=False, initial=True)
    field_order = ["team_name", "username", "password1", "password2", "sample"]


class PlayerForm(forms.ModelForm):
    class Meta:
        model = Player
        fields = ["name", "number", "role", "active"]

    def clean_number(self):
        n = self.cleaned_data["number"]
        if self.instance.team.players.filter(number=n).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Этот номер уже занят, проверьте также архив.")
        return n


class GameForm(forms.ModelForm):
    class Meta:
        model = Game
        fields = ["opponent", "date", "venue", "against"]
        widgets = {"date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})}

    def clean_date(self):
        day = self.cleaned_data["date"]
        if day > timezone.localdate():
            raise forms.ValidationError("Можно внести только сыгранный матч.")
        return day

    def clean(self):
        values = super().clean()
        if values.get("opponent") and values.get("date"):
            key = " ".join(values["opponent"].split()).casefold()
            same = self.instance.team.games.filter(opponent_key=key, date=values["date"])
            if same.exclude(pk=self.instance.pk).exists():
                raise forms.ValidationError("Игра с этим соперником за выбранную дату уже есть.")
        return values


def count(label):
    return forms.IntegerField(label=label, min_value=0, max_value=150,
                              initial=0, required=False, widget=forms.NumberInput(
                                  attrs={"inputmode": "numeric", "placeholder": "0"}))


class LineForm(forms.Form):
    played = forms.BooleanField(label="Играл", required=False)
    twos = count("Попал за 2")
    threes = count("Попал за 3")
    shots = count("Броски с игры")
    free = count("Забил штрафных")
    rebounds = count("Подборы")
    assists = count("Передачи")

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        for key in self.fields.keys() - {"played"}:
            data[key] = data[key] or 0
        if not data["played"] and any(data.values()):
            raise forms.ValidationError("Отметьте участие или обнулите показатели.")
        if data["twos"] + data["threes"] > data["shots"]:
            raise forms.ValidationError("Попаданий больше, чем бросков с игры.")
        return data
