import re
from datetime import timedelta
from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy.orm import aliased
from sqlalchemy import func, text
import app.models as models
from app.extensions import db

cliente_bp = Blueprint('cliente', __name__, template_folder='templates', static_folder='static')


 # TIPO: Helper Function
# DESCRIZIONE: Restituisce un set contenente i codici dei posti (es. "1A") già prenotati per un determinato volo.
def posti_occupati_volo(volo):
    return {b.posto for b in volo.biglietti}


# TIPO: Helper Function
# DESCRIZIONE: Analizza il numero di fila del posto per determinare la classe (Luxury, Business, Economy).
def classe_da_posto(posto):
    try:
        match = re.match(r"(\d+)", posto)
        if not match: return 'ECONOMY'
        fila = int(match.group(1))
        if fila <= 2: return 'LUXURY'   
        elif fila <= 5: return 'BUSINESS'  
        return 'ECONOMY'  
    except Exception:
        return 'ECONOMY'
    

# TIPO: Helper Function
# DESCRIZIONE: Esegue il calcolo matematico del prezzo finale sommando base, classe e extra.
def calcola_prezzo(prezzo_base, classe, bag_stiva, bag_mano, priority):

    prezzo = float(prezzo_base)
    if classe == 'BUSINESS': prezzo += 100.0
    elif classe == 'LUXURY': prezzo += 250.0
    prezzo += bag_stiva * 20
    prezzo += bag_mano * 10
    if priority: prezzo += 15
    return prezzo



# TIPO: Helper Function
# DESCRIZIONE: Cerca un passeggero nel DB tramite documento. Se non esiste lo crea, se esiste aggiorna i dati.
def get_or_create_passeggero(doc, nome, cognome, eta):

    passeggero = models.Passeggero.query.get(doc)
    if not passeggero:
        passeggero = models.Passeggero(id_code=doc, nome=nome, cognome=cognome, eta=int(eta))
        db.session.add(passeggero)
    else:
        passeggero.nome = nome
        passeggero.cognome = cognome
        passeggero.eta = int(eta)
    db.session.flush()
    return passeggero


# TIPO: Helper Function (Query Complessa)
# DESCRIZIONE: Cerca due voli consecutivi che collegano partenza e destinazione tramite uno scalo intermedio, rispettando tempi minimi e massimi di coincidenza.
def trova_voli_con_scalo(decollo, atterraggio, data_cercata):
    
    V1 = aliased(models.Volo)
    T1 = aliased(models.Tratta)
    V2 = aliased(models.Volo)
    T2 = aliased(models.Tratta)

    orarioArrivoV1 = V1.data_volo + (T1.durata * text("INTERVAL '1 minute'"))
    limiteMin = orarioArrivoV1 + text("INTERVAL '120 minutes'")
    limiteMax = orarioArrivoV1 + text("INTERVAL '240 minutes'")

    combinazioni = (db.session.query(V1, V2, T1, T2) 
        .join(T1, V1.tratta == T1.id_tratta) 
        .join(T2, T1.atterraggio == T2.decollo) 
        .join(V2, V2.tratta == T2.id_tratta) 
        .filter(
            T1.decollo == decollo,                
            T2.atterraggio == atterraggio,       
            func.date(V1.data_volo) == data_cercata,
            V2.data_volo >= limiteMin,
            V2.data_volo <= limiteMax
        ).all())
    
    risultati = []
    for v1, v2, t1, t2 in combinazioni:
        p1 = calcola_prezzo(v1.prezzo_base, 'ECONOMY', 0, 0, False)
        p2 = calcola_prezzo(v2.prezzo_base, 'ECONOMY', 0, 0, False)
        
        data_arrivo_v1 = v1.data_volo + timedelta(minutes=t1.durata)
        tempo_scalo = (v2.data_volo - data_arrivo_v1).total_seconds() / 3600
        durata_totale = t1.durata + t2.durata + int(tempo_scalo * 60)

        risultati.append({
            'volo1': v1,
            'volo2': v2,
            'aeroporto_scalo': t1.atterraggio, 
            'tempo_scalo_ore': round(tempo_scalo, 1),
            'durata_totale': durata_totale,
            'prezzo_stimato': int(p1 + p2)
        })
    return risultati

# TIPO: Route GET
# DESCRIZIONE: Gestisce la pagina principale di ricerca. Recupera gli aeroporti per le select ed esegue la query dei voli (diretti e scalo) se i parametri sono presenti.
@cliente_bp.route('/ricerca_voli', methods=['GET'])
def ricerca_voli():
    
    
    decollo = request.args.get('decollo', '').strip().upper()
    atterraggio = request.args.get('atterraggio', '').strip().upper()
    data = request.args.get('data', '')
   
    aeroporti_partenza = (db.session.query(models.Aereoporto)
                          .join(models.Tratta, models.Aereoporto.iata == models.Tratta.decollo)
                          .group_by(models.Aereoporto.iata)
                          .order_by(models.Aereoporto.citta)
                          .all())
    aeroporti_arrivo = (db.session.query(models.Aereoporto)
                        .join(models.Tratta, models.Aereoporto.iata == models.Tratta.atterraggio)
                        .distinct()
                        .all())

    voliDiretti = []
    voliScalo = []
  
    if decollo and atterraggio and data:
        voliDiretti = (db.session.query(models.Volo)
                       .join(models.Tratta)
                       .filter(models.Tratta.decollo == decollo, models.Tratta.atterraggio == atterraggio, func.date(models.Volo.data_volo) == data)
                       .all())
        
        voliScalo = trova_voli_con_scalo(decollo, atterraggio, data)

    return render_template('cliente/risultati_ricerca.html',
        aeroporti_partenza=aeroporti_partenza, aeroporti_arrivo=aeroporti_arrivo,
        voli_andata_diretti=voliDiretti, voli_andata_scalo=voliScalo,
        selected_decollo=decollo, selected_atterraggio=atterraggio,
        data=data
    )


# TIPO: Route GET
# DESCRIZIONE: Mostra i dettagli di un singolo volo diretto prima della selezione posti.
@cliente_bp.route('/volo/<int:id_volo>')
@login_required
def dettaglio_volo(id_volo):

    volo = models.Volo.query.get_or_404(id_volo)
    nPasseggeri = int(request.args.get('num_passeggeri', 1))
    return render_template('cliente/dettaglio_volo.html', volo=volo, num_passeggeri=nPasseggeri)


# TIPO: Route GET
# DESCRIZIONE: Simile a dettaglio_volo, ma gestisce una coppia di voli (soluzione con scalo).
@cliente_bp.route('/dettaglio_scalo/<int:id_volo1>/<int:id_volo2>')
@login_required
def dettaglio_scalo(id_volo1, id_volo2):

    volo1 = models.Volo.query.get_or_404(id_volo1)
    volo2 = models.Volo.query.get_or_404(id_volo2)
    nPasseggeri = int(request.args.get('num_passeggeri', 1))
    return render_template('cliente/dettaglio_scalo.html', volo1=volo1, volo2=volo2, num_passeggeri=nPasseggeri)


# TIPO: Route POST
# DESCRIZIONE: Prepara la mappa dei posti e il form per i bagagli per N passeggeri.
@cliente_bp.route('/seleziona_posto/<int:id_volo>', methods=['POST'])
@login_required
def seleziona_posto(id_volo):

    volo = models.Volo.query.get_or_404(id_volo)
    num_passeggeri = int(request.form.get('num_passeggeri', 1))
    
    preferenze_passeggeri = []
    for i in range(1, num_passeggeri + 1):
        preferenze_passeggeri.append({
            'index': i,
            'bag_stiva': int(request.form.get(f'bagagli_stiva_{i}', 0)),
            'bag_mano': int(request.form.get(f'bagagli_mano_{i}', 0)),
            'priority': f'priority_{i}' in request.form
        })

    return render_template('cliente/seleziona_posto.html',
        volo=volo, preferenze_passeggeri=preferenze_passeggeri,
        num_passeggeri=num_passeggeri, posti_occupati=posti_occupati_volo(volo)
    )


# TIPO: Route POST
# DESCRIZIONE: Gestisce la selezione posti per due voli distinti in un'unica schermata.
@cliente_bp.route('/seleziona_posti_scalo/<int:id_volo1>/<int:id_volo2>', methods=['POST'])
@login_required
def seleziona_posti_scalo(id_volo1, id_volo2):

    volo1 = models.Volo.query.get_or_404(id_volo1)
    volo2 = models.Volo.query.get_or_404(id_volo2)
    nPasseggeri = int(request.form.get('num_passeggeri', 1))
    
    prefPasseggeri = []
    for i in range(1, nPasseggeri + 1):
        prefPasseggeri.append({
            'index': i,
            'bag_stiva1': int(request.form.get(f'bagagli_stiva1_{i}', 0)),
            'bag_mano1': int(request.form.get(f'bagagli_mano1_{i}', 0)),
            'priority1': f'priority1_{i}' in request.form,
            'bag_stiva2': int(request.form.get(f'bagagli_stiva2_{i}', 0)),
            'bag_mano2': int(request.form.get(f'bagagli_mano2_{i}', 0)),
            'priority2': f'priority2_{i}' in request.form,
        })

    return render_template('cliente/seleziona_posti_scalo.html',
        volo1=volo1, volo2=volo2, preferenze_passeggeri=prefPasseggeri,
        num_passeggeri=nPasseggeri,
        posti_occupati1=posti_occupati_volo(volo1), posti_occupati2=posti_occupati_volo(volo2)
    )


# TIPO: Route POST
# # DESCRIZIONE: Riceve i dati del form posti, calcola i prezzi definitivi e mostra il riepilogo prima del pagamento.
@cliente_bp.route('/riepilogo/<int:id_volo>', methods=['POST'])
@login_required
def riepilogo(id_volo):
    

    volo = models.Volo.query.get_or_404(id_volo)
    num_passeggeri = int(request.form.get('num_passeggeri', 1))
    dati_finali = []
    totale_generale = 0.0

    for i in range(1, num_passeggeri + 1):
        posto = request.form.get(f'posto_{i}')
        if not posto:
            flash(f"Manca il posto per il passeggero {i}", "danger")
            return redirect(url_for('cliente.seleziona_posto', id_volo=id_volo))
        
        classe = classe_da_posto(posto)
        stiva = int(request.form.get(f'bagagli_stiva_{i}', 0))
        mano = int(request.form.get(f'bagagli_mano_{i}', 0))
        prio = request.form.get(f'priority_{i}') == 'True'
        
        prezzo_singolo = calcola_prezzo(volo.prezzo_base, classe, stiva, mano, prio)
        totale_generale += prezzo_singolo

        dati_finali.append({
            'index': i, 'posto': posto, 'classe': classe,
            'stiva': stiva, 'mano': mano, 'prio': prio,
            'prezzo': int(prezzo_singolo)
        })
    
    return render_template('cliente/riepilogo.html', volo=volo, dati_finali=dati_finali, num_passeggeri=num_passeggeri, totale_generale=totale_generale)
    
# TIPO: Route POST
# DESCRIZIONE: Versione del riepilogo per i voli con scalo. Aggrega i costi dei due voli per ogni passeggero.
@cliente_bp.route('/riepilogo_scalo/<int:id_volo1>/<int:id_volo2>', methods=['POST'])
@login_required
def riepilogo_scalo(id_volo1, id_volo2):


    volo1 = models.Volo.query.get_or_404(id_volo1)
    volo2 = models.Volo.query.get_or_404(id_volo2)
    num_passeggeri = int(request.form.get('num_passeggeri', 1))
    dati_finali = []
    totale_generale = 0.0

    for i in range(1, num_passeggeri + 1):
        posto1 = request.form.get(f'posto1_{i}')
        classe1 = classe_da_posto(posto1)
        stiva1 = int(request.form.get(f'bagagli_stiva1_{i}', 0))
        mano1 = int(request.form.get(f'bagagli_mano1_{i}', 0))
        prio1 = request.form.get(f'priority1_{i}') == 'True'
        prezzo1 = calcola_prezzo(volo1.prezzo_base, classe1, stiva1, mano1, prio1)

        posto2 = request.form.get(f'posto2_{i}')
        classe2 = classe_da_posto(posto2)
        stiva2 = int(request.form.get(f'bagagli_stiva2_{i}', 0))
        mano2 = int(request.form.get(f'bagagli_mano2_{i}', 0))
        prio2 = request.form.get(f'priority2_{i}') == 'True'
        prezzo2 = calcola_prezzo(volo2.prezzo_base, classe2, stiva2, mano2, prio2)

        totale_passeggero = prezzo1 + prezzo2
        totale_generale += totale_passeggero

        dati_finali.append({
            'index': i,
            'posto1': posto1, 'classe1': classe1, 'prezzo1': int(prezzo1),
            'stiva1': stiva1, 'mano1': mano1, 'prio1': prio1,
            'posto2': posto2, 'classe2': classe2, 'prezzo2': int(prezzo2),
            'stiva2': stiva2, 'mano2': mano2, 'prio2': prio2,
            'totale': totale_passeggero
        })

    return render_template('cliente/riepilogo_scalo.html', volo1=volo1, volo2=volo2, dati_finali=dati_finali, num_passeggeri=num_passeggeri, totale_generale=totale_generale)
    
    
# TIPO: Route POST (Action)
# DESCRIZIONE: Crea i passeggeri e salva i biglietti nel DB. Gestisce la transazione.
@cliente_bp.route('/conferma_acquisto/<int:id_volo>', methods=['POST'])
@login_required
def conferma_acquisto(id_volo):


    volo = models.Volo.query.get_or_404(id_volo)
    num_passeggeri = int(request.form.get('num_passeggeri', 1))

    try:
        biglietti = []
        for i in range(1, num_passeggeri + 1):
            nome = request.form.get(f'nome_pass_{i}')
            cognome = request.form.get(f'cognome_pass_{i}')
            doc = request.form.get(f'doc_pass_{i}')
            eta = request.form.get(f'eta_pass_{i}')
            if not all([nome, cognome, doc, eta]): raise Exception

            passeggero = get_or_create_passeggero(doc, nome, cognome, eta)
            
            biglietto = models.Biglietto(
                cliente=current_user.id_utente,
                volo=volo.id_volo,
                passeggero_id=passeggero.id_code,
                posto=request.form.get(f'posto_{i}'),
                classe=request.form.get(f'classe_{i}'),
                bagagli_stiva=int(request.form.get(f'stiva_{i}', 0)),
                bagagli_mano=int(request.form.get(f'mano_{i}', 0)),
                priority=request.form.get(f'prio_{i}') == 'True',
                prezzo=int(float(request.form.get(f'prezzo_{i}')))
            )
            biglietti.append(biglietto)

        db.session.add_all(biglietti)
        db.session.commit()
        flash(f"Acquisto completato per {num_passeggeri} biglietti!", "success")
        return redirect(url_for('cliente.i_miei_biglietti'))

    except Exception as e:
        db.session.rollback()
        flash(f"Errore durante l'acquisto.", "danger")
        return redirect(url_for('cliente.ricerca_voli'))


 # TIPO: Route POST (Action)
# DESCRIZIONE: Simile a conferma_acquisto, ma genera due biglietti separati per ogni passeggero (uno per tratta).
@cliente_bp.route('/conferma_acquisto_scalo/<int:id_volo1>/<int:id_volo2>', methods=['POST'])
@login_required
def conferma_acquisto_scalo(id_volo1, id_volo2):

    volo1 = models.Volo.query.get_or_404(id_volo1)
    volo2 = models.Volo.query.get_or_404(id_volo2)
    num_passeggeri = int(request.form.get('num_passeggeri', 1))

    try:
        biglietti = []
        for i in range(1, num_passeggeri + 1):
            nome = request.form.get(f'nome_pass_{i}')
            cognome = request.form.get(f'cognome_pass_{i}')
            doc = request.form.get(f'doc_pass_{i}')
            eta = request.form.get(f'eta_pass_{i}')
            if not all([nome, cognome, doc, eta]): raise Exception

            passeggero = get_or_create_passeggero(doc, nome, cognome, eta)

            b1 = models.Biglietto(
                cliente=current_user.id_utente, volo=volo1.id_volo, passeggero_id=passeggero.id_code,
                posto=request.form.get(f'posto1_{i}'), classe=request.form.get(f'classe1_{i}'),
                bagagli_stiva=int(request.form.get(f'stiva1_{i}', 0)), bagagli_mano=int(request.form.get(f'mano1_{i}', 0)),
                priority=request.form.get(f'prio1_{i}') == 'True', prezzo=int(float(request.form.get(f'prezzo1_{i}')))
            )
            b2 = models.Biglietto(
                cliente=current_user.id_utente, volo=volo2.id_volo, passeggero_id=passeggero.id_code,
                posto=request.form.get(f'posto2_{i}'), classe=request.form.get(f'classe2_{i}'),
                bagagli_stiva=int(request.form.get(f'stiva2_{i}', 0)), bagagli_mano=int(request.form.get(f'mano2_{i}', 0)),
                priority=request.form.get(f'prio2_{i}') == 'True', prezzo=int(float(request.form.get(f'prezzo2_{i}')))
            )
            biglietti.extend([b1, b2])

        db.session.add_all(biglietti)
        db.session.commit()
        flash(f"Prenotazione completata per {num_passeggeri} passeggeri!", "success")
        return redirect(url_for('cliente.i_miei_biglietti'))

    except Exception:
        db.session.rollback()
        flash("Errore durante l'acquisto.", "danger")
        return redirect(url_for('cliente.ricerca_voli'))
    


# TIPO: Route GET
# DESCRIZIONE: Recupera tutti i biglietti acquistati dall'utente corrente dal DB.
@cliente_bp.route('/miei_biglietti')
@login_required
def i_miei_biglietti():


    biglietti = models.Biglietto.query.filter_by(cliente=current_user.id_utente).order_by(models.Biglietto.id_biglietto.desc()).all()
    return render_template('cliente/miei_biglietti.html', biglietti=biglietti)


# TIPO: API/JSON
# DESCRIZIONE: Restituisce la lista di aeroporti disponibili escludendo quello di partenza selezionato.
@cliente_bp.route('/aeroporti_destinazione/<decollo>')
def aeroporti_destinazione_cliente(decollo):
    
    
    aeroporti = db.session.query(models.Aereoporto).filter(models.Aereoporto.iata != decollo).order_by(models.Aereoporto.citta).all()
    return jsonify([{"iata": a.iata, "citta": a.citta} for a in aeroporti])