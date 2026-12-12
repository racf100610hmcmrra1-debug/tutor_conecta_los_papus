import os
import random
import string
import sqlite3
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash

app = Flask(__name__)
app.secret_key = 'tutor_conecta_clave_super_secreta_cecytem'
DB_NAME = 'tutor_conecta.db'
GRUPOS_DISPONIBLES = ['105', '205', '305', '405', '505', '605']
SEMESTRES_DISPONIBLES = ['1', '2', '3', '4', '5', '6']

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def generar_password_unica():
    caracteres = string.ascii_uppercase + string.digits
    return 'TC-' + ''.join(random.choices(caracteres, k=6))

def init_db():
    conn = get_db()
    c = conn.cursor()
    
    # Tabla de usuarios (5 roles: alumno, docente, tutor, orientacion, admin)
    c.execute('''CREATE TABLE IF NOT EXISTS usuarios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        rol TEXT NOT NULL,
        nombre TEXT NOT NULL,
        correo TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        grupo TEXT,
        semestre TEXT DEFAULT '1',
        materia TEXT,
        telefono TEXT,
        hijos_cantidad INTEGER,
        estado TEXT DEFAULT 'activo',
        es_primer_admin INTEGER DEFAULT 0
    )''')

    # Relación explícita entre tutores y alumnos autorizados.
    c.execute('''CREATE TABLE IF NOT EXISTS tutor_alumnos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tutor_id INTEGER NOT NULL,
        alumno_id INTEGER NOT NULL,
        UNIQUE(tutor_id, alumno_id),
        FOREIGN KEY(tutor_id) REFERENCES usuarios(id),
        FOREIGN KEY(alumno_id) REFERENCES usuarios(id)
    )''')

    # Tabla académica (Asistencias, Inasistencias, Calificaciones por materia, Recuperación)
    c.execute('''CREATE TABLE IF NOT EXISTS academico (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        alumno_id INTEGER NOT NULL,
        materia TEXT NOT NULL,
        parcial1 REAL DEFAULT 0.0,
        parcial2 REAL DEFAULT 0.0,
        parcial3 REAL DEFAULT 0.0,
        calificacion REAL DEFAULT 0.0,
        asistencias INTEGER DEFAULT 0,
        inasistencias INTEGER DEFAULT 0,
        en_recuperacion INTEGER DEFAULT 0,
        observaciones TEXT DEFAULT '',
        FOREIGN KEY(alumno_id) REFERENCES usuarios(id)
    )''')

    # Tabla de Quejas (Observaciones a lo largo del ciclo escolar editables por docente y orientación)
    c.execute('''CREATE TABLE IF NOT EXISTS quejas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        alumno_id INTEGER NOT NULL,
        autor_nombre TEXT NOT NULL,
        autor_rol TEXT NOT NULL,
        observacion TEXT NOT NULL,
        fecha TEXT NOT NULL,
        FOREIGN KEY(alumno_id) REFERENCES usuarios(id)
    )''')

    # Tabla de Reportes (Lista de reportes editable por docente y orientación)
    c.execute('''CREATE TABLE IF NOT EXISTS reportes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        alumno_id INTEGER NOT NULL,
        autor_nombre TEXT NOT NULL,
        autor_rol TEXT NOT NULL,
        titulo TEXT NOT NULL,
        descripcion TEXT NOT NULL,
        fecha TEXT NOT NULL,
        FOREIGN KEY(alumno_id) REFERENCES usuarios(id)
    )''')

    # Tabla de Avisos
    c.execute('''CREATE TABLE IF NOT EXISTS avisos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        autor_nombre TEXT NOT NULL,
        autor_rol TEXT NOT NULL,
        titulo TEXT NOT NULL,
        mensaje TEXT NOT NULL,
        alcance TEXT NOT NULL,
        destino TEXT,
        fecha TEXT NOT NULL
    )''')

    columnas_usuarios = [fila['name'] for fila in c.execute("PRAGMA table_info(usuarios)").fetchall()]
    if 'semestre' not in columnas_usuarios:
        c.execute("ALTER TABLE usuarios ADD COLUMN semestre TEXT DEFAULT '1'")
    c.execute("""UPDATE usuarios SET semestre =
        CASE substr(COALESCE(grupo, '105'), 1, 1)
        WHEN '1' THEN '1' WHEN '2' THEN '2' WHEN '3' THEN '3'
        WHEN '4' THEN '4' WHEN '5' THEN '5' WHEN '6' THEN '6'
        ELSE '1' END WHERE semestre IS NULL OR semestre = ''""")
    # Primer Administrador por defecto
    c.execute("SELECT * FROM usuarios WHERE rol = 'admin' AND es_primer_admin = 1")
    if not c.fetchone():
        c.execute('''INSERT INTO usuarios (rol, nombre, correo, password, telefono, estado, es_primer_admin)
                     VALUES (?, ?, ?, ?, ?, ?, ?)''',
                  ('admin', 'Administrador Principal', 'admin@cecytem.mx', 'ADMIN123', '5500000000', 'activo', 1))

    # Activar cuentas antiguas de docente y orientación que quedaron pendientes.
    c.execute("UPDATE usuarios SET estado = 'activo' WHERE rol IN ('docente', 'orientacion') AND estado = 'pendiente'")

    conn.commit()
    conn.close()

# --- RUTAS DE INICIO, REGISTRO Y LOGIN ---

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/registro', methods=['POST'])
def registro():
    rol = request.form.get('rol')
    nombre = request.form.get('nombre').strip()
    correo = request.form.get('correo').strip().lower()
    grupo = request.form.get('grupo', '').strip().upper()
    semestre = grupo[0] if grupo else '1'
    materia = request.form.get('materia', '').strip()
    telefono = request.form.get('telefono', '').strip()
    hijos_cantidad = request.form.get('hijos_cantidad', 0)

    if rol in ['alumno', 'docente'] and grupo not in GRUPOS_DISPONIBLES:
        flash('Selecciona un grupo válido: 105, 205, 305, 405, 505 o 605.', 'danger')
        return redirect(url_for('index'))

    if rol == 'alumno' and not correo.endswith('@soycecytem.mx'):
        flash('Error: El correo de alumno debe terminar estrictamente en @soycecytem.mx', 'danger')
        return redirect(url_for('index'))

    password_generada = generar_password_unica()
    # Docentes y Orientación pueden entrar inmediatamente, sin aprobación del administrador.
    estado = 'activo'

    conn = get_db()
    c = conn.cursor()
    try:
        c.execute('''INSERT INTO usuarios (rol, nombre, correo, password, grupo, materia, telefono, hijos_cantidad, estado)
                     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                  (rol, nombre, correo, password_generada, grupo, materia, telefono, hijos_cantidad or 0, estado))
        nuevo_id = c.lastrowid
        if rol in ['alumno', 'docente']:
            c.execute('UPDATE usuarios SET semestre = ? WHERE id = ?', (semestre, nuevo_id))

        if rol == 'alumno':
            for mat in ['Pensamiento Matemático', 'Ciencias', 'Filosofía']:
                c.execute('''INSERT INTO academico (alumno_id, materia, parcial1, parcial2, parcial3, calificacion, asistencias, inasistencias, en_recuperacion)
                             VALUES (?, ?, 0, 0, 0, 0, 0, 0, 0)''', (nuevo_id, mat))

        conn.commit()
        flash(f'¡Registro exitoso! Tu contraseña única generada es: {password_generada}. Ya puedes iniciar sesión.', 'success')
    except sqlite3.IntegrityError:
        flash('Error: Ese correo electrónico ya está registrado.', 'danger')
    finally:
        conn.close()

    return redirect(url_for('index'))

@app.route('/login', methods=['POST'])
def login():
    rol = request.form.get('rol')
    correo = request.form.get('correo').strip().lower()
    password = request.form.get('password').strip()

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM usuarios WHERE correo = ? AND password = ? AND rol = ?", (correo, password, rol))
    user = c.fetchone()
    conn.close()

    if not user:
        flash('Credenciales incorrectas o perfil no coincide.', 'danger')
        return redirect(url_for('index'))

    if user['estado'] == 'pendiente':
        if rol in ['docente', 'orientacion']:
            conn = get_db()
            conn.execute("UPDATE usuarios SET estado = 'activo' WHERE id = ?", (user['id'],))
            conn.commit()
            conn.close()
        else:
            flash('Tu cuenta aún está pendiente de aprobación por el Administrador Principal.', 'warning')
            return redirect(url_for('index'))

    session['user_id'] = user['id']
    session['rol'] = user['rol']
    session['nombre'] = user['nombre']
    session['grupo'] = user['grupo']
    session['materia'] = user['materia']
    session['es_primer_admin'] = user['es_primer_admin']

    return redirect(url_for(f"panel_{rol}"))

@app.route('/recuperar', methods=['GET', 'POST'])
def recuperar():
    if request.method == 'POST':
        correo = request.form.get('correo').strip().lower()
        rol = request.form.get('rol')
        conn = get_db()
        c = conn.cursor()
        c.execute("SELECT * FROM usuarios WHERE correo = ? AND rol = ?", (correo, rol))
        user = c.fetchone()
        if user:
            nueva_pass = generar_password_unica()
            c.execute("UPDATE usuarios SET password = ? WHERE id = ?", (nueva_pass, user['id']))
            conn.commit()
            flash(f'Contraseña recuperada para {user["nombre"]}. Nueva contraseña única: {nueva_pass}', 'success')
        else:
            flash('No se encontró ningún usuario con ese correo y perfil.', 'danger')
        conn.close()
    return render_template('recuperar.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

# --- PANEL 1: ALUMNO ---

@app.route('/panel/alumno')
def panel_alumno():
    if session.get('rol') != 'alumno':
        return redirect(url_for('index'))
    conn = get_db()
    c = conn.cursor()
    uid = session['user_id']
    c.execute("SELECT * FROM usuarios WHERE id = ?", (uid,))
    alumno = c.fetchone()
    grupo = alumno['grupo']
    session['grupo'] = grupo
    c.execute("SELECT * FROM academico WHERE alumno_id = ?", (uid,))
    academico = c.fetchall()
    c.execute("SELECT * FROM quejas WHERE alumno_id = ? ORDER BY id DESC", (uid,))
    quejas = c.fetchall()
    c.execute("SELECT * FROM reportes WHERE alumno_id = ? ORDER BY id DESC", (uid,))
    reportes = c.fetchall()
    c.execute('''SELECT * FROM avisos WHERE alcance = 'todos' 
                 OR (alcance = 'grupo' AND destino = ?) 
                 OR (alcance = 'individual' AND destino = ?) ORDER BY id DESC''', (grupo, str(uid)))
    avisos = c.fetchall()
    conn.close()
    return render_template('panel_alumno.html', alumno=alumno, academico=academico,
                           quejas=quejas, reportes=reportes, avisos=avisos)

@app.route('/alumno/actualizar_perfil', methods=['POST'])
def actualizar_perfil_alumno():
    if session.get('rol') != 'alumno':
        return redirect(url_for('index'))
    semestre = request.form.get('semestre', '').strip()
    if semestre not in SEMESTRES_DISPONIBLES:
        flash('Selecciona un semestre válido.', 'danger')
        return redirect(url_for('panel_alumno'))
    grupo = f'{semestre}05'
    conn = get_db()
    conn.execute("UPDATE usuarios SET semestre = ?, grupo = ? WHERE id = ?",
                 (semestre, grupo, session['user_id']))
    conn.commit()
    conn.close()
    session['grupo'] = grupo
    flash(f'Perfil actualizado: semestre {semestre}, grupo {grupo}.', 'success')
    return redirect(url_for('panel_alumno'))

# --- PANEL 2: DOCENTE ---

@app.route('/panel/docente')
def panel_docente():
    if session.get('rol') != 'docente':
        return redirect(url_for('index'))
    conn = get_db()
    c = conn.cursor()
    grupo_docente = session.get('grupo')
    c.execute("SELECT * FROM usuarios WHERE rol = 'alumno' AND grupo = ? ORDER BY nombre", (grupo_docente,))
    alumnos = c.fetchall()
    c.execute('''SELECT a.*, u.nombre as alumno_nombre, u.grupo
                 FROM academico a JOIN usuarios u ON a.alumno_id = u.id
                 WHERE u.rol = 'alumno' AND u.grupo = ?
                 ORDER BY u.nombre, a.materia''', (grupo_docente,))
    academico = c.fetchall()
    c.execute('''SELECT q.*, u.nombre as alumno_nombre, u.grupo FROM quejas q
                 JOIN usuarios u ON q.alumno_id = u.id
                 WHERE u.rol = 'alumno' AND u.grupo = ? ORDER BY q.id DESC''', (grupo_docente,))
    quejas = c.fetchall()
    c.execute('''SELECT r.*, u.nombre as alumno_nombre, u.grupo FROM reportes r
                 JOIN usuarios u ON r.alumno_id = u.id
                 WHERE u.rol = 'alumno' AND u.grupo = ? ORDER BY r.id DESC''', (grupo_docente,))
    reportes = c.fetchall()
    c.execute("SELECT * FROM avisos ORDER BY id DESC")
    avisos = c.fetchall()
    conn.close()
    return render_template('panel_docente.html', alumnos=alumnos, academico=academico,
                           quejas=quejas, reportes=reportes, avisos=avisos, grupo_docente=grupo_docente)

# --- PANEL 4: ORIENTACIÓN ---

@app.route('/panel/orientacion')
def panel_orientacion():
    if session.get('rol') != 'orientacion':
        return redirect(url_for('index'))
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM usuarios WHERE rol = 'alumno' ORDER BY grupo, nombre")
    alumnos = c.fetchall()
    c.execute('''SELECT a.*, u.nombre as alumno_nombre, u.grupo 
                 FROM academico a JOIN usuarios u ON a.alumno_id = u.id
                 ORDER BY u.grupo, u.nombre, a.materia''')
    academico = c.fetchall()
    c.execute('''SELECT q.*, u.nombre as alumno_nombre, u.grupo FROM quejas q 
                 JOIN usuarios u ON q.alumno_id = u.id ORDER BY q.id DESC''')
    quejas = c.fetchall()
    c.execute('''SELECT r.*, u.nombre as alumno_nombre, u.grupo FROM reportes r 
                 JOIN usuarios u ON r.alumno_id = u.id ORDER BY r.id DESC''')
    reportes = c.fetchall()
    c.execute("SELECT * FROM avisos ORDER BY id DESC")
    avisos = c.fetchall()
    conn.close()
    return render_template('panel_orientacion.html', alumnos=alumnos, academico=academico,
                           quejas=quejas, reportes=reportes, avisos=avisos)

# --- ACCIONES COMPARTIDAS (DOCENTE / ORIENTACIÓN / ADMIN) ---

@app.route('/accion/guardar_calificacion', methods=['POST'])
def guardar_calificacion():
    if session.get('rol') not in ['docente', 'orientacion', 'admin']:
        return redirect(url_for('index'))
    alumno_id = request.form.get('alumno_id')
    materia_sel = request.form.get('materia_select')
    materia_txt = request.form.get('materia_custom', '').strip()
    materia = materia_txt if materia_txt else materia_sel
    if session.get('rol') == 'docente':
        check = get_db()
        ok = check.execute("SELECT id FROM usuarios WHERE id=? AND rol='alumno' AND grupo=?",
                           (alumno_id, session.get('grupo'))).fetchone()
        check.close()
        if not ok:
            flash('No puedes modificar alumnos que no pertenecen a tu grupo.', 'danger')
            return redirect(url_for('panel_docente'))

    p1 = float(request.form.get('parcial1') or 0)
    p2 = float(request.form.get('parcial2') or 0)
    p3 = float(request.form.get('parcial3') or 0)
    promedio = round((p1 + p2 + p3) / 3, 1)
    en_rec = 1 if (request.form.get('en_recuperacion') or promedio < 6.0) else 0

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id FROM academico WHERE alumno_id = ? AND LOWER(materia) = LOWER(?)", (alumno_id, materia))
    existe = c.fetchone()
    if existe:
        c.execute('''UPDATE academico SET materia=?, parcial1=?, parcial2=?, parcial3=?, calificacion=?, en_recuperacion=? WHERE id=?''',
                  (materia, p1, p2, p3, promedio, en_rec, existe['id']))
    else:
        c.execute('''INSERT INTO academico (alumno_id, materia, parcial1, parcial2, parcial3, calificacion, asistencias, inasistencias, en_recuperacion)
                     VALUES (?, ?, ?, ?, ?, ?, 0, 0, ?)''', (alumno_id, materia, p1, p2, p3, promedio, en_rec))
    conn.commit()
    conn.close()
    flash(f'Calificaciones guardadas en {materia} (Promedio: {promedio}).', 'success')
    return redirect(request.referrer)

@app.route('/accion/pase_lista', methods=['POST'])
def pase_lista():
    if session.get('rol') not in ['docente', 'orientacion', 'admin']:
        return redirect(url_for('index'))
    materia_sel = request.form.get('materia_select')
    materia_txt = request.form.get('materia_custom', '').strip()
    materia = materia_txt if materia_txt else materia_sel
    presentes = request.form.getlist('presente')

    conn = get_db()
    c = conn.cursor()
    if session.get('rol') == 'docente':
        c.execute("SELECT id FROM usuarios WHERE rol = 'alumno' AND grupo = ?", (session.get('grupo'),))
    else:
        c.execute("SELECT id FROM usuarios WHERE rol = 'alumno'")
    todos = [str(r['id']) for r in c.fetchall()]

    for aid in todos:
        c.execute("SELECT id FROM academico WHERE alumno_id = ? AND LOWER(materia) = LOWER(?)", (aid, materia))
        if not c.fetchone():
            c.execute("INSERT INTO academico (alumno_id, materia, asistencias, inasistencias) VALUES (?, ?, 0, 0)", (aid, materia))
        if aid in presentes:
            c.execute("UPDATE academico SET asistencias = asistencias + 1 WHERE alumno_id = ? AND LOWER(materia) = LOWER(?)", (aid, materia))
        else:
            c.execute("UPDATE academico SET inasistencias = inasistencias + 1 WHERE alumno_id = ? AND LOWER(materia) = LOWER(?)", (aid, materia))
    conn.commit()
    conn.close()
    flash(f'Asistencias e inasistencias actualizadas en {materia}.', 'success')
    return redirect(request.referrer)

@app.route('/accion/editar_asistencia_falta', methods=['POST'])
def editar_asistencia_falta():
    if session.get('rol') not in ['docente', 'orientacion', 'admin']:
        return redirect(url_for('index'))
    reg_id = request.form.get('reg_id')
    asistencias = int(request.form.get('asistencias') or 0)
    inasistencias = int(request.form.get('inasistencias') or 0)
    en_rec = 1 if request.form.get('en_recuperacion') else 0

    conn = get_db()
    c = conn.cursor()
    if session.get('rol') == 'docente':
        ok = c.execute("""SELECT a.id FROM academico a JOIN usuarios u ON u.id=a.alumno_id
                          WHERE a.id=? AND u.rol='alumno' AND u.grupo=?""",
                       (reg_id, session.get('grupo'))).fetchone()
        if not ok:
            conn.close()
            flash('No puedes modificar registros de otro grupo.', 'danger')
            return redirect(url_for('panel_docente'))
    c.execute("UPDATE academico SET asistencias=?, inasistencias=?, en_recuperacion=? WHERE id=?",
              (asistencias, inasistencias, en_rec, reg_id))
    conn.commit()
    conn.close()
    flash('Asistencias y faltas actualizadas.', 'success')
    return redirect(request.referrer)

@app.route('/accion/crear_queja', methods=['POST'])
def crear_queja():
    if session.get('rol') not in ['docente', 'orientacion', 'admin']:
        return redirect(url_for('index'))
    alumno_id = request.form.get('alumno_id')
    if session.get('rol') == 'docente':
        check = get_db()
        ok = check.execute("SELECT id FROM usuarios WHERE id=? AND rol='alumno' AND grupo=?",
                           (alumno_id, session.get('grupo'))).fetchone()
        check.close()
        if not ok:
            flash('No puedes registrar información para alumnos de otro grupo.', 'danger')
            return redirect(url_for('panel_docente'))
    observacion = request.form.get('observacion')
    fecha = datetime.now().strftime("%Y-%m-%d %H:%M")
    conn = get_db()
    c = conn.cursor()
    c.execute('''INSERT INTO quejas (alumno_id, autor_nombre, autor_rol, observacion, fecha)
                 VALUES (?, ?, ?, ?, ?)''', (alumno_id, session['nombre'], session['rol'], observacion, fecha))
    conn.commit()
    conn.close()
    flash('Observación / Queja registrada.', 'success')
    return redirect(request.referrer)

@app.route('/accion/editar_queja', methods=['POST'])
def editar_queja():
    if session.get('rol') not in ['docente', 'orientacion', 'admin']:
        return redirect(url_for('index'))
    qid = request.form.get('queja_id')
    observacion = request.form.get('observacion')
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE quejas SET observacion=? WHERE id=?", (observacion, qid))
    conn.commit()
    conn.close()
    flash('Observación / Queja editada correctamente.', 'success')
    return redirect(request.referrer)

@app.route('/accion/crear_reporte', methods=['POST'])
def crear_reporte():
    if session.get('rol') not in ['docente', 'orientacion', 'admin']:
        return redirect(url_for('index'))
    alumno_id = request.form.get('alumno_id')
    if session.get('rol') == 'docente':
        check = get_db()
        ok = check.execute("SELECT id FROM usuarios WHERE id=? AND rol='alumno' AND grupo=?",
                           (alumno_id, session.get('grupo'))).fetchone()
        check.close()
        if not ok:
            flash('No puedes registrar información para alumnos de otro grupo.', 'danger')
            return redirect(url_for('panel_docente'))
    titulo = request.form.get('titulo')
    descripcion = request.form.get('descripcion')
    fecha = datetime.now().strftime("%Y-%m-%d %H:%M")
    conn = get_db()
    c = conn.cursor()
    c.execute('''INSERT INTO reportes (alumno_id, autor_nombre, autor_rol, titulo, descripcion, fecha)
                 VALUES (?, ?, ?, ?, ?, ?)''', (alumno_id, session['nombre'], session['rol'], titulo, descripcion, fecha))
    conn.commit()
    conn.close()
    flash('Reporte agregado a la lista.', 'success')
    return redirect(request.referrer)

@app.route('/accion/editar_reporte', methods=['POST'])
def editar_reporte():
    if session.get('rol') not in ['docente', 'orientacion', 'admin']:
        return redirect(url_for('index'))
    rid = request.form.get('reporte_id')
    titulo = request.form.get('titulo')
    descripcion = request.form.get('descripcion')
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE reportes SET titulo=?, descripcion=? WHERE id=?", (titulo, descripcion, rid))
    conn.commit()
    conn.close()
    flash('Reporte editado correctamente.', 'success')
    return redirect(request.referrer)

@app.route('/accion/publicar_aviso', methods=['POST'])
def publicar_aviso():
    if session.get('rol') not in ['docente', 'orientacion', 'admin']:
        return redirect(url_for('index'))
    titulo = request.form.get('titulo')
    mensaje = request.form.get('mensaje')
    alcance = request.form.get('alcance')
    destino = request.form.get('destino', '').strip().upper()
    fecha = datetime.now().strftime("%Y-%m-%d %H:%M")
    conn = get_db()
    c = conn.cursor()
    c.execute('''INSERT INTO avisos (autor_nombre, autor_rol, titulo, mensaje, alcance, destino, fecha)
                 VALUES (?, ?, ?, ?, ?, ?, ?)''', (session['nombre'], session['rol'], titulo, mensaje, alcance, destino, fecha))
    conn.commit()
    conn.close()
    flash('Aviso publicado.', 'success')
    return redirect(request.referrer)

# --- PANEL 3: TUTOR ---

@app.route('/panel/tutor')
def panel_tutor():
    if session.get('rol') != 'tutor':
        return redirect(url_for('index'))
    conn = get_db()
    c = conn.cursor()
    c.execute("""SELECT u.id, u.nombre, u.grupo
                 FROM tutor_alumnos ta
                 JOIN usuarios u ON u.id = ta.alumno_id
                 WHERE ta.tutor_id = ? AND u.rol = 'alumno'
                 ORDER BY u.grupo, u.nombre""", (session['user_id'],))
    hijos = c.fetchall()
    c.execute("""SELECT a.*, u.nombre AS alumno_nombre, u.grupo, u.id AS alumno_id
                 FROM academico a
                 JOIN usuarios u ON u.id = a.alumno_id
                 JOIN tutor_alumnos ta ON ta.alumno_id = u.id
                 WHERE ta.tutor_id = ?
                 ORDER BY u.grupo, u.nombre, a.materia""", (session['user_id'],))
    academico = c.fetchall()
    c.execute("""SELECT r.*, u.nombre AS alumno_nombre, u.grupo
                 FROM reportes r
                 JOIN usuarios u ON u.id = r.alumno_id
                 JOIN tutor_alumnos ta ON ta.alumno_id = u.id
                 WHERE ta.tutor_id = ? ORDER BY r.id DESC""", (session['user_id'],))
    reportes = c.fetchall()
    c.execute("""SELECT q.*, u.nombre AS alumno_nombre, u.grupo
                 FROM quejas q
                 JOIN usuarios u ON u.id = q.alumno_id
                 JOIN tutor_alumnos ta ON ta.alumno_id = u.id
                 WHERE ta.tutor_id = ? ORDER BY q.id DESC""", (session['user_id'],))
    observaciones = c.fetchall()
    # Lista de alumnos disponible para vinculación; la relación se guarda por ID, no por coincidencia de nombre.
    c.execute("SELECT id, nombre, grupo FROM usuarios WHERE rol='alumno' ORDER BY grupo, nombre")
    alumnos_disponibles = c.fetchall()
    conn.close()
    return render_template('panel_tutor.html', hijos=hijos, academico=academico,
                           reportes=reportes, observaciones=observaciones,
                           alumnos_disponibles=alumnos_disponibles)

@app.route('/tutor/vincular_hijo', methods=['POST'])
def tutor_vincular_hijo():
    if session.get('rol') != 'tutor':
        return redirect(url_for('index'))
    alumno_id = request.form.get('alumno_id', '').strip()
    conn = get_db()
    c = conn.cursor()
    alumno = c.execute("SELECT id FROM usuarios WHERE id=? AND rol='alumno'", (alumno_id,)).fetchone()
    if not alumno:
        conn.close()
        flash('Selecciona un alumno válido.', 'danger')
        return redirect(url_for('panel_tutor'))
    try:
        c.execute("INSERT INTO tutor_alumnos (tutor_id, alumno_id) VALUES (?, ?)",
                  (session['user_id'], alumno_id))
        conn.commit()
        flash('Alumno vinculado a tu perfil de tutor.', 'success')
    except sqlite3.IntegrityError:
        flash('Este alumno ya está vinculado a tu perfil.', 'warning')
    finally:
        conn.close()
    return redirect(url_for('panel_tutor'))

@app.route('/tutor/quitar_hijo/<int:alumno_id>', methods=['POST'])
def tutor_quitar_hijo(alumno_id):
    if session.get('rol') != 'tutor':
        return redirect(url_for('index'))
    conn = get_db()
    conn.execute("DELETE FROM tutor_alumnos WHERE tutor_id=? AND alumno_id=?",
                 (session['user_id'], alumno_id))
    conn.commit()
    conn.close()
    flash('Se quitó el vínculo del perfil de tutor.', 'success')
    return redirect(url_for('panel_tutor'))

# --- PANEL 5: ADMINISTRADOR ---

@app.route('/panel/admin')
def panel_admin():
    if session.get('rol') != 'admin':
        return redirect(url_for('index'))
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM usuarios ORDER BY rol, nombre")
    usuarios = c.fetchall()
    c.execute("SELECT * FROM usuarios WHERE estado = 'pendiente'")
    solicitudes = c.fetchall()
    conn.close()
    return render_template('panel_admin.html', usuarios=usuarios, solicitudes=solicitudes,
                           es_primer_admin=session.get('es_primer_admin'))

@app.route('/admin/aprobar/<int:uid>')
def aprobar_usuario(uid):
    if session.get('rol') != 'admin' or session.get('es_primer_admin') != 1:
        flash('Solo el Primer Administrador puede aprobar solicitudes.', 'danger')
        return redirect(url_for('panel_admin'))
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE usuarios SET estado = 'activo' WHERE id = ?", (uid,))
    conn.commit()
    conn.close()
    flash('Usuario aprobado.', 'success')
    return redirect(url_for('panel_admin'))

@app.route('/admin/editar_usuario', methods=['POST'])
def admin_editar_usuario():
    if session.get('rol') != 'admin':
        return redirect(url_for('index'))
    uid = request.form.get('id')
    nombre = request.form.get('nombre')
    correo = request.form.get('correo')
    grupo = request.form.get('grupo')
    materia = request.form.get('materia')
    telefono = request.form.get('telefono')
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE usuarios SET nombre=?, correo=?, grupo=?, materia=?, telefono=? WHERE id=?",
              (nombre, correo, grupo, materia, telefono, uid))
    conn.commit()
    conn.close()
    flash('Usuario actualizado.', 'success')
    return redirect(url_for('panel_admin'))

@app.route('/admin/eliminar/<int:uid>')
def admin_eliminar_usuario(uid):
    if session.get('rol') != 'admin':
        return redirect(url_for('index'))
    conn = get_db()
    c = conn.cursor()
    c.execute("DELETE FROM usuarios WHERE id = ? AND es_primer_admin = 0", (uid,))
    c.execute("DELETE FROM academico WHERE alumno_id = ?", (uid,))
    c.execute("DELETE FROM quejas WHERE alumno_id = ?", (uid,))
    c.execute("DELETE FROM reportes WHERE alumno_id = ?", (uid,))
    conn.commit()
    conn.close()
    flash('Usuario eliminado.', 'warning')
    return redirect(url_for('panel_admin'))

if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)
