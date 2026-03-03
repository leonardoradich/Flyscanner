from datetime import datetime
from flask import Blueprint, jsonify, render_template, request, redirect, url_for, flash
from flask_login import current_user, login_required
from sqlalchemy import func, or_, and_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import aliased
from ..extensions import db
from .. import models



compagnia_bp = Blueprint('compagnia', __name__, template_folder='templates')


# Route: DASHBOARD
# Natura: Pagina HTML (GET)
# Descrizione: Mostra la panoramica della compagnia aerea.

@compagnia_bp.route('/dashboard')
@login_required
def dashboard():
    compagnia = models.CompagniaAerea.query.get(current_user.id_utente)
    
    tratte = (models.Tratta.query
              .join(models.Volo)
              .join(models.Aereo)
              .filter(models.Aereo.compagnia == current_user.id_utente)
              .distinct().all())
    
    nazioni = db.session.query(models.Aereoporto.nazione).distinct().order_by(models.Aereoporto.nazione).all()
    lista_nazioni = [n[0] for n in nazioni]
    
    statisticheVoli = (db.session.query(
                            models.Volo.id_volo,
                            models.Tratta.decollo,
                            models.Tratta.atterraggio,
                            models.Volo.data_volo,
                            func.count(models.Biglietto.id_biglietto).label('biglietti_venduti'),
                            func.sum(models.Biglietto.prezzo).label('incasso_volo')
                        )
                        .join(models.Tratta, models.Volo.tratta == models.Tratta.id_tratta)
                        .join(models.Aereo, models.Volo.aereo == models.Aereo.id_aereo)
                        .outerjoin(models.Biglietto, models.Volo.id_volo == models.Biglietto.volo)
                        .filter(models.Aereo.compagnia == current_user.id_utente)
                        .group_by(models.Volo.id_volo, models.Tratta.decollo, models.Tratta.atterraggio, models.Volo.data_volo)
                        .order_by(models.Volo.data_volo.desc())
                        .all())

    return render_template('compagnia/dashboard.html', 
                           compagnia=compagnia, 
                           tratte=tratte,
                           nazioni=lista_nazioni,
                           statistiche=statisticheVoli)



# Route: API STATISTICHE COPERTURA
# Natura: API JSON (GET - AJAX)
# Descrizione: Calcola la percentuale di voli internazionali vs locali
#              per una specifica nazione data in input.

@compagnia_bp.route('/api/stats_copertura/<nazione>')
@login_required
def api_stats_copertura(nazione):
    Partenza = aliased(models.Aereoporto)
    Arrivo = aliased(models.Aereoporto)

    voliInteressati = (db.session.query(
        Partenza.nazione.label('nazione_partenza'),
        Arrivo.nazione.label('nazione_arrivo')
    )
    .select_from(models.Volo)
    .join(models.Tratta, models.Volo.tratta == models.Tratta.id_tratta) 
    .join(models.Aereo, models.Volo.aereo == models.Aereo.id_aereo)
    .join(Partenza, models.Tratta.decollo == Partenza.iata)
    .join(Arrivo, models.Tratta.atterraggio == Arrivo.iata)
    .filter(models.Aereo.compagnia == current_user.id_utente)
    .filter(or_(Partenza.nazione == nazione, Arrivo.nazione == nazione))
    .all())

    nInternazionali = 0
    nLocali = 0

    for v in voliInteressati:
        if v.nazione_partenza == v.nazione_arrivo:
            nLocali += 1
        else:
            nInternazionali += 1

    total_voli = nInternazionali + nLocali
    percentuale = round((nInternazionali / total_voli) * 100, 1) if total_voli > 0 else 0

    return jsonify({
        'nazione': nazione,
        'internazionali': nInternazionali,
        'domestici': nLocali,
        'percentuale': percentuale
    })



# Route: GESTISCI TRATTA
# Natura: Pagina HTML (GET)
# Descrizione: Mostra i dettagli di una specifica tratta e l'elenco
#              di tutti i voli associati ad essa.

@compagnia_bp.route('/gestisci_tratta/<int:id_tratta>')
@login_required
def gestisci_tratta(id_tratta):
    tratta = models.Tratta.query.get_or_404(id_tratta)
    
    voliAssociatiTratta = (models.Volo.query
            .join(models.Aereo, models.Volo.aereo == models.Aereo.id_aereo)
            .filter(models.Aereo.compagnia == current_user.id_utente, models.Volo.tratta == id_tratta)
            .all())
            
    return render_template('compagnia/gestisci_tratta.html', tratta=tratta, voli=voliAssociatiTratta)



# Route: NUOVA TRATTA
# Natura: Form Page (GET) & Action (POST)
# Descrizione: Gestisce la creazione di una nuova tratta.
#              Crea contemporaneamente una 'Tratta' e il primo 'Volo'.

@compagnia_bp.route('/nuova_tratta', methods=['GET', 'POST'])
@login_required
def nuova_tratta():
    richiedente = current_user.id_utente
    aereoporti = models.Aereoporto.query.order_by(models.Aereoporto.citta).all()
    aerei = models.Aereo.query.filter_by(compagnia=richiedente).all()

    if request.method == 'POST':
        decollo = request.form.get('decollo')
        atterraggio = request.form.get('atterraggio')
        durata = request.form.get('durata')
        data = request.form.get('data_volo')
        idAereo = request.form.get('aereo')
        prezzo = request.form.get('prezzo')

        if not all([decollo, atterraggio, durata, data, idAereo, prezzo]):
            flash("Compila tutti i campi!", "warning")
            return redirect(url_for('compagnia.nuova_tratta'))

        if decollo == atterraggio:
            flash("Decollo e atterraggio non possono coincidere!", "danger")
            return redirect(url_for('compagnia.nuova_tratta'))

        try:
            dataValida = datetime.fromisoformat(data)
            prezzo_float = float(prezzo)
            if prezzo_float < 0: raise ValueError
        except Exception:
            flash("Formato data o prezzo non valido!", "danger")
            return redirect(url_for('compagnia.nuova_tratta'))

        nuovaTratta = models.Tratta(decollo=decollo, atterraggio=atterraggio, durata=int(durata))
        db.session.add(nuovaTratta)
        db.session.commit()
        db.session.refresh(nuovaTratta)

        nuovo_volo = models.Volo(
            tratta=nuovaTratta.id_tratta, 
            aereo=idAereo, 
            data_volo=dataValida,
            prezzo_base=prezzo_float
        )
        db.session.add(nuovo_volo)
        db.session.commit()

        flash("Tratta e primo volo creati con successo!", "success")
        return redirect(url_for('compagnia.gestisci_tratta', id_tratta=nuovaTratta.id_tratta))

    return render_template('compagnia/nuova_tratta.html', aereoporti=aereoporti, aerei=aerei)



# Route: API AEROPORTI DESTINAZIONE
# Natura: API JSON (GET - AJAX)
# Descrizione: Restituisce gli aeroporti disponibili per l'atterraggio
# dato un aeroporto di partenza, escludendo tratte già esistenti.
# Seve per popolare dinamicamente il dropdown di atterraggio nella creazione di una nuova tratta.

@compagnia_bp.route('/aeroporti_destinazione/<iata_decollo>')
@login_required
def aeroporti_destinazione(iata_decollo):
    tratteEsitenti = (db.session.query(models.Tratta.atterraggio)
                                 .join(models.Volo)
                                 .join(models.Aereo)
                                 .filter(models.Aereo.compagnia == current_user.id_utente,
                                         models.Tratta.decollo == iata_decollo))
    
    destinazioni = models.Aereoporto.query.filter(
        and_(
            ~models.Aereoporto.iata.in_(tratteEsitenti),
            models.Aereoporto.iata != iata_decollo
        )
    ).all()

    return jsonify([{'iata': a.iata, 'citta': a.citta} for a in destinazioni])



# Route: API AEREI LIBERI
# Natura: API JSON (GET - AJAX)
# Descrizione: Trova gli aerei della compagnia che NON hanno voli programmati
#              nella data richiesta.

@compagnia_bp.route('/aerei_liberi/<data_volo>')
@login_required
def aerei_liberi(data_volo):
    try:
        dataValida = datetime.fromisoformat(data_volo)
    except Exception:
        return jsonify([])

    aereiOccupati = db.session.query(models.Volo.aereo).filter(func.date(models.Volo.data_volo) == dataValida.date())
    
    disponibili = models.Aereo.query.filter(
        models.Aereo.compagnia == current_user.id_utente,
        ~models.Aereo.id_aereo.in_(aereiOccupati)
    ).all()

    return jsonify([{'id': a.id_aereo, 'modello': a.modello} for a in disponibili])


# Route: AGGIUNGI VOLO
# Natura: Form Page (GET) & Action (POST)
# Descrizione: Aggiunge un nuovo volo a una tratta già esistente.

@compagnia_bp.route('/add_volo/<int:id_tratta>', methods=['GET', 'POST'])
@login_required
def add_volo(id_tratta):
    tratta = models.Tratta.query.get_or_404(id_tratta)
    aerei = models.Aereo.query.filter_by(compagnia=current_user.id_utente).all()

    if request.method == 'POST':
        try:
            prezzo = float(request.form.get('prezzo'))
            if prezzo < 0: raise ValueError
            
            nuovo_volo = models.Volo(
                tratta=id_tratta, 
                aereo=request.form.get('aereo'), 
                data_volo=request.form.get('data_volo'),
                prezzo_base=prezzo
            )
            
            db.session.add(nuovo_volo)
            db.session.commit()
            flash("Volo aggiunto con successo!", "success")
            return redirect(url_for('compagnia.gestisci_tratta', id_tratta=id_tratta))
        
        except SQLAlchemyError:
             db.session.rollback()
             flash("Errore Database.", "danger")
        except ValueError:
             flash("Prezzo inserito non valido.", "danger")

        return redirect(url_for('compagnia.add_volo', id_tratta=id_tratta))
  
    return render_template('compagnia/add_volo.html', tratta=tratta, aerei=aerei)


# Route: ELIMINAZIONE VOLO
# Natura: Action (POST Only)
# Descrizione: Elimina un volo specifico. Se era l'ultimo della tratta, elimina anche la tratta.

@compagnia_bp.route('/delete_volo/<int:id_volo>', methods=['POST'])
@login_required
def delete_volo(id_volo):
    volo = models.Volo.query.get_or_404(id_volo)
    tratta_id = volo.tratta

    try:
        db.session.delete(volo)
        db.session.commit()

        if models.Tratta.query.get(tratta_id):
            flash("Volo eliminato con successo!", "success")
            return redirect(url_for('compagnia.gestisci_tratta', id_tratta=tratta_id))
        else:
            flash("Tutti i voli della tratta sono stati eliminati. La tratta è stata rimossa automaticamente.", "info")
            return redirect(url_for('compagnia.dashboard'))

    except SQLAlchemyError:
        db.session.rollback()
        flash("Errore durante l'eliminazione del volo.", "danger")
        return redirect(url_for('compagnia.gestisci_tratta', id_tratta=tratta_id))