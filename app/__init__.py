def create_app():
    import logging

    from dotenv import load_dotenv
    from flask import Flask
    from flask_wtf.csrf import CSRFProtect

    from app.config import Config
    from app.extensions import init_db
    from app.models import Base
    from app.routes import bp
    from app.storage import StorageBackend
    from app.util import ensure_dirs

    load_dotenv()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    cfg = Config()
    app = Flask(__name__)
    app.config.from_object(cfg)

    ensure_dirs(cfg.STORAGE_ROOT)
    engine = init_db(cfg.DATABASE_URL)
    Base.metadata.create_all(bind=engine)

    app.storage = StorageBackend(cfg.STORAGE_ROOT)
    CSRFProtect(app)
    app.register_blueprint(bp)

    return app
