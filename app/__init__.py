import threading

from flask import Flask

from config import Config

from .extensions import db, socketio


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    socketio.init_app(app, async_mode="threading", cors_allowed_origins="*")

    from .api import api_bp
    from .transcriber import transcriber
    from .views import views_bp
    from . import sockets

    app.register_blueprint(views_bp)
    app.register_blueprint(api_bp)

    transcriber.configure(app.config)
    threading.Thread(target=transcriber.preload, daemon=True).start()

    with app.app_context():
        db.create_all()

    return app
