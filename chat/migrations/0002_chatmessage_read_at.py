from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("chat", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="chatmessage",
            name="read_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddIndex(
            model_name="chatmessage",
            index=models.Index(
                fields=["pickup_request", "sender", "read_at"],
                name="chat_unread_idx",
            ),
        ),
    ]
