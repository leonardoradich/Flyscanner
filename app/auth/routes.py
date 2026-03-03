from datetime import date
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from ..models import Cliente, Utente
from ..extensions import db
from flask_login import current_user, login_user, logout_user, login_required

auth_bp = Blueprint('auth', __name__, template_folder='templates')


# Route: LOGIN
# Natura: Pagina HTML (GET) & Action (POST)
# Descrizione: Gestisce l'autenticazione degli utenti (Compagnie e Clienti).
#              Verifica le credenziali, imposta il ruolo in sessione e effettua il login.

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        user = Utente.query.filter_by(email=email).first()
        if user and user.password == password:
            login_user(user)
            if user.compagnia:
                session['role'] = 'compagnia'
            elif user.cliente:
                session['role'] = 'cliente'
            flash('Login effettuato', 'success')
            return redirect(url_for('index'))
        flash('Credenziali non valide', 'danger')
    return render_template('auth/login.html')


# Route: LOGOUT
# Natura: Action (GET)
# Descrizione: Termina la sessione dell'utente corrente e reindirizza alla pagina di login.

@auth_bp.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('auth.login'))


# Route: REGISTRAZIONE
# Natura: Pagina HTML (GET) & Action (POST)
# Descrizione: Permette la registrazione di nuovi utenti nel sistema.
#              Crea sia l'entità 'Utente' che l'entità 'Cliente' collegata.

@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        nickname = request.form['nome']
        email = request.form['email']
        data_nascita = request.form['data_nascita']
        password = request.form['password']
        if Utente.query.filter_by(email=email).first():
            flash('Email già registrata', 'warning')
            return redirect(url_for('auth.register'))
        user = Utente(nickname=nickname, email=email, password=password)
        db.session.add(user)
        db.session.flush()
        cliente = Cliente(id_cliente=user.id_utente, data_nascita=date.fromisoformat(data_nascita))
        db.session.add(cliente)

        db.session.commit()
        flash('Registrazione completata', 'success')
        return redirect(url_for('auth.login'))
    return render_template('auth/register.html')


# Route: MODIFICA PROFILO
# Natura: Pagina HTML (GET) & Action (POST)
# Descrizione: Consente all'utente loggato di aggiornare i propri dati 
#              personali (email, password, nickname). Gestisce conflitti di email.

@auth_bp.route('/modifica', methods=['GET', 'POST'])
@login_required 
def modifica():
   
    if request.method == 'POST':
        try:
            current_user.nickname = request.form['nickname']
            current_user.email = request.form['email']
            
            nuova_pass = request.form.get('password')
            if nuova_pass:
                current_user.password = nuova_pass
            
            db.session.commit()
            flash('Profilo aggiornato con successo', 'success')
            return redirect(url_for('index')) 
            
        except Exception as e:
            db.session.rollback()
            flash('Errore durante l\'aggiornamento. Email già in uso?', 'danger')

    return render_template('auth/modifica.html', user=current_user)


# Route: ELIMINA ACCOUNT
# Natura: Action (POST)
# Descrizione: Elimina definitivamente l'account dell'utente e i dati correlati
#              dal database, effettuando poi il logout forzato.

@auth_bp.route('/elimina', methods=['GET', 'POST']) 
@login_required 
def elimina():

    if request.method == 'POST':
        try:
            if current_user.cliente:
                db.session.delete(current_user.cliente)
            
            db.session.delete(current_user)
            db.session.commit()
            
            logout_user()
            session.clear()
            
            flash('Account eliminato definitivamente.', 'success')
            return redirect(url_for('index'))
            
        except Exception as e:
            db.session.rollback()
            flash('Errore durante l\'eliminazione.', 'danger')
            return redirect(url_for('auth.modifica'))
        
    return redirect(url_for('auth.modifica'))