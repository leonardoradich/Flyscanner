from flask import Flask, render_template
from .extensions import db, migrate, login_manager
from .config import Config


def create_app(config_object=Config):
    app = Flask(__name__, static_folder="static", template_folder="templates")
    app.config.from_object(config_object)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'

    from .auth.routes import auth_bp
    from .compagnia.routes import compagnia_bp
    from .cliente.routes import cliente_bp
   

    app.register_blueprint(auth_bp)
    app.register_blueprint(compagnia_bp, url_prefix='/compagnia')
    app.register_blueprint(cliente_bp, url_prefix='/cliente')
    

    from .models import Utente

    @app.route('/')
    def index():
        from app.models import Aereoporto, Tratta

        aeroporti_partenza = (
            db.session.query(Aereoporto)
            .join(Tratta, Aereoporto.iata == Tratta.decollo)
            .distinct()
            .all()
        )
        aeroporti_arrivo = []

        return render_template(
            'index.html',
            aeroporti=aeroporti_partenza,
            aeroporti_arrivo=aeroporti_arrivo,
            voli=[]
        )


    @login_manager.user_loader
    def load_user(user_id):
        return Utente.query.get(int(user_id))

    return app
