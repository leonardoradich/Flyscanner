from .extensions import db
from flask_login import UserMixin
import enum



class Utente(UserMixin, db.Model):
    __tablename__ = "utenti"

    id_utente = db.Column(db.Integer, primary_key=True)
    nickname = db.Column(db.String(50), nullable=False)
    password = db.Column(db.String(255), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False)

    cliente = db.relationship("Cliente", uselist=False, back_populates="utente")
    compagnia = db.relationship("CompagniaAerea", uselist=False, back_populates="utente")

    def get_id(self):
        return str(self.id_utente)

class CompagniaAerea(db.Model):
    __tablename__ = "compagnie_aeree"
    id_compagnia = db.Column(db.Integer, db.ForeignKey("utenti.id_utente"), primary_key=True)
    ragione_sociale = db.Column(db.String(100), unique=True, nullable=False)
    fatturato = db.Column(db.Integer, default=0)

    utente = db.relationship("Utente", back_populates="compagnia")
    aerei = db.relationship("Aereo", back_populates="compagnia_rel", cascade="all,delete-orphan")

class Cliente(db.Model):
    __tablename__ = "clienti"
    id_cliente = db.Column(db.Integer, db.ForeignKey("utenti.id_utente"), primary_key=True)
    data_nascita = db.Column(db.Date, nullable=False)
    assistenza = db.Column(db.Boolean, default=False)

    utente = db.relationship("Utente", back_populates="cliente")
    biglietti = db.relationship("Biglietto", back_populates="cliente_rel", cascade="all,delete-orphan")

class Aereo(db.Model):
    __tablename__ = "aerei"
    id_aereo = db.Column(db.Integer, primary_key=True)
    modello = db.Column(db.String(50), nullable=False)
    compagnia = db.Column(db.Integer, db.ForeignKey("compagnie_aeree.id_compagnia"), nullable=False)


    compagnia_rel = db.relationship("CompagniaAerea", back_populates="aerei")
    voli = db.relationship("Volo", back_populates="aereo_rel")

    @property
    def posti_totali(self):
        if "737" in self.modello:
            return 120
        elif "A320" in self.modello:
            return 150
        return 90 
    
class Aereoporto(db.Model):
    __tablename__ = "aereoporti"
    iata = db.Column(db.String(3), primary_key=True)
    nome = db.Column(db.String(50), unique=True, nullable=False)
    citta = db.Column(db.String(50), nullable=False)
    nazione = db.Column(db.String(50), nullable=False)

class Tratta(db.Model):
    __tablename__ = "tratte"
    id_tratta = db.Column(db.Integer, primary_key=True)
    durata = db.Column(db.Integer)

    decollo = db.Column(db.String(3), db.ForeignKey("aereoporti.iata"), nullable=False)
    atterraggio = db.Column(db.String(3), db.ForeignKey("aereoporti.iata"), nullable=False)
    volo_rel = db.relationship("Volo", back_populates="tratta_rel")

class Volo(db.Model):
    __tablename__ = "voli"

    id_volo = db.Column(db.Integer, primary_key=True)
    data_volo = db.Column(db.DateTime, nullable=False)
    tratta = db.Column(db.Integer, db.ForeignKey("tratte.id_tratta"), nullable=False)
    aereo = db.Column(db.Integer, db.ForeignKey("aerei.id_aereo"), nullable=False)   
    prezzo_base = db.Column(db.Float, nullable=False, default=50.0)


    tratta_rel = db.relationship("Tratta", back_populates="volo_rel")
    aereo_rel = db.relationship("Aereo", back_populates="voli")
    biglietti = db.relationship("Biglietto", back_populates="volo_rel", cascade="all,delete-orphan")

class Passeggero(db.Model):
    __tablename__ = "passeggeri"
  
    id_code = db.Column(db.String(9), primary_key=True) 
    nome = db.Column(db.String(50), nullable=False)
    cognome = db.Column(db.String(50), nullable=False)
    eta = db.Column(db.Integer, nullable=False)

    biglietti = db.relationship("Biglietto", back_populates="passeggero_rel")

class Biglietto(db.Model):
    __tablename__ = "biglietti"
    id_biglietto = db.Column(db.Integer, primary_key=True)
    cliente = db.Column(db.Integer, db.ForeignKey("clienti.id_cliente", ondelete="CASCADE"), nullable=False)
    volo = db.Column(db.Integer, db.ForeignKey("voli.id_volo"), nullable=False)
    passeggero_id = db.Column(db.String(9), db.ForeignKey("passeggeri.id_code", ondelete="CASCADE"), nullable=False)
    posto = db.Column(db.String(5))
    classe = db.Column(db.String(20), nullable=False) 
    bagagli_stiva = db.Column(db.Integer, default=0)
    bagagli_mano = db.Column(db.Integer, default=0)
    priority = db.Column(db.Boolean, default=False)
    prezzo = db.Column(db.Integer, nullable=False) 

    cliente_rel = db.relationship("Cliente", back_populates="biglietti")
    volo_rel = db.relationship("Volo", back_populates="biglietti")
    passeggero_rel = db.relationship("Passeggero", back_populates="biglietti")