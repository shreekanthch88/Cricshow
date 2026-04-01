from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("auction", "0004_remove_player_photo_url_remove_team_photo_url_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="player",
            name="player_id",
            field=models.PositiveIntegerField(blank=True, null=True, unique=True),
        ),
    ]
