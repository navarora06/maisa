from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileRequired
from wtforms import BooleanField, FileField, SelectField, StringField, SubmitField
from wtforms.validators import DataRequired, Length


SOURCE_LANGUAGES = [
    ("fi-FI", "Finnish"),
    ("en-US", "English (US)"),
    ("sv-SE", "Swedish"),
    ("de-DE", "German"),
    ("fr-FR", "French"),
    ("es-ES", "Spanish"),
    ("it-IT", "Italian"),
    ("nl-NL", "Dutch"),
    ("pl-PL", "Polish"),
    ("ru-RU", "Russian"),
]


class UploadAudioForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired(), Length(max=255)])
    source_language = SelectField("Audio language", choices=SOURCE_LANGUAGES, default="fi-FI")
    translate_to_english = BooleanField("Translate transcription to English")
    audio = FileField(
        "Audio file",
        validators=[
            FileRequired(),
            FileAllowed(["wav", "mp3", "mp4", "m4a", "ogg", "flac", "webm"], "Audio files only."),
        ],
    )
    submit = SubmitField("Upload & Process")
