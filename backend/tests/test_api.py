from datetime import datetime
from io import BytesIO

import pytest

from app import permissions_pdf, services

PERMISSION_FORM = {
    "cedula": "1712640265", "cargo": "Analista de Laboratorio",
    "direccion": "Dirección de Acreditación en Laboratorios",
    "hora_desde": "08:00", "hora_hasta": "17:00",
    "tipo_permiso": "citas_medicas", "motivo": "Trámite", "observaciones": "",
}
SIGNED_REQUEST = b"%PDF-1.4 firmado solicitante"
SIGNED_APPROVAL = b"%PDF-1.4 firmado aprobador"


def create_permission(client, headers, data, **extra):
    fields = {**PERMISSION_FORM, **data, **extra}
    fields.setdefault("fecha_fin", fields.get("fecha"))
    return client.post("/api/permisos", data=fields, headers=headers)


def upload_signed(client, permission_id, headers, content=SIGNED_REQUEST):
    return client.put(
        f"/api/permisos/{permission_id}/documento-firmado",
        files={"archivo": ("firmado.pdf", content, "application/pdf")}, headers=headers,
    )


def ask(client, headers, data, **extra):
    created = create_permission(client, headers, data, **extra)
    if created.status_code != 201:
        return created
    return upload_signed(client, created.json()["id"], headers)


def approve(client, permission_id, headers, content=SIGNED_APPROVAL):
    return client.put(
        f"/api/permisos/{permission_id}/revisar",
        files={"archivo": ("firmado.pdf", content, "application/pdf")},
        data={"aprobado": "true"}, headers=headers,
    )


@pytest.fixture(autouse=True)
def fake_permission_pdf(monkeypatch):
    def build(permission):
        return b"%PDF-1.4 generado"
    monkeypatch.setattr(permissions_pdf, "build_permission_pdf", build)


def auth(client, username, password):
    token = client.post("/api/auth/login", data={"username": username, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def base(client, admin_headers):
    """Área, rol, horario activo y un empleado listo para timbrar."""
    area = client.post("/api/areas", json={"nombre": "Inspección", "iniciales": "DAI"}, headers=admin_headers).json()
    rol = client.post("/api/roles", json={"role_name": "Gestor técnico de expediente"}, headers=admin_headers).json()
    client.post("/api/horarios", json={
        "hora_ingreso": "08:00", "almuerzo": "13:00", "regreso_almuerzo": "14:00",
        "salida": "17:00", "minutos_almuerzo": 30, "is_active": True,
    }, headers=admin_headers)
    res = client.post("/api/users", json={
        "nombres": "Ana", "apellidos": "Mora", "email": "ana@sae.gob.ec", "username": "ana",
        "password": "secreta123", "id_area": area["id"], "id_rol": rol["id"],
    }, headers=admin_headers)
    assert res.status_code == 201, res.text
    return {"area": area, "rol": rol, "emp": auth(client, "ana.mora", "secreta123")}


DAY_WORK = [{"descripcion": "Revisión de expedientes", "horas": 8}]


def punch_at(client, monkeypatch, headers, hhmm, lugar="oficina", actividades=DAY_WORK):
    h, m = map(int, hhmm.split(":"))
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, h, m))
    return client.post("/api/biometrico/timbrar", json={"lugar": lugar, "actividades": actividades}, headers=headers)


def test_login_and_token(client):
    assert client.post("/api/auth/login", data={"username": "admin", "password": "mala"}).status_code == 401
    assert client.get("/api/areas").status_code == 401


def test_catalogs_crud_and_access(client, admin_headers, base):
    # Duplicado de iniciales, sin importar mayúsculas
    dup = client.post("/api/areas", json={"nombre": "Otra", "iniciales": "dai"}, headers=admin_headers)
    assert dup.status_code == 409

    area_id = base["area"]["id"]
    res = client.put(f"/api/areas/{area_id}", json={"nombre": "Inspección", "iniciales": "DAI", "is_active": False}, headers=admin_headers)
    assert res.json()["is_active"] is False

    # El empleado ve los catálogos pero no los modifica
    assert client.get("/api/roles", headers=base["emp"]).status_code == 200
    assert client.post("/api/roles", json={"role_name": "Director de área"}, headers=base["emp"]).status_code == 403
    assert client.get("/api/users", headers=base["emp"]).status_code == 403


def test_employee_with_inactive_area_rejected(client, admin_headers, base):
    area_id = base["area"]["id"]
    client.put(f"/api/areas/{area_id}", json={"nombre": "Inspección", "iniciales": "DAI", "is_active": False}, headers=admin_headers)
    res = client.post("/api/users", json={
        "nombres": "Luis", "apellidos": "Paz", "email": "luis@sae.gob.ec", "username": "luis",
        "password": "secreta123", "id_area": area_id, "id_rol": base["rol"]["id"],
    }, headers=admin_headers)
    assert res.status_code == 422


def test_schedule_order_and_single_active(client, admin_headers, base):
    bad = {"hora_ingreso": "09:00", "almuerzo": "08:00", "regreso_almuerzo": "14:00", "salida": "17:00"}
    assert client.post("/api/horarios", json=bad, headers=admin_headers).status_code == 422

    new_user = {"hora_ingreso": "07:30", "almuerzo": "12:30", "regreso_almuerzo": "13:30", "salida": "16:30", "is_active": True}
    assert client.post("/api/horarios", json=new_user, headers=admin_headers).status_code == 201
    active_ones = [h for h in client.get("/api/horarios", headers=admin_headers).json() if h["is_active"]]
    assert len(active_ones) == 1 and active_ones[0]["hora_ingreso"] == "07:30:00"


def test_full_day_on_time(client, monkeypatch, base):
    emp = base["emp"]
    r = punch_at(client, monkeypatch, emp, "07:55", "domicilio")
    assert r.status_code == 200 and r.json()["atraso"] is False and r.json()["lugar"] == "domicilio"
    assert punch_at(client, monkeypatch, emp, "13:05").json()["almuerzo"]
    r = punch_at(client, monkeypatch, emp, "13:30")
    assert r.json()["exceso_almuerzo"] is False
    assert punch_at(client, monkeypatch, emp, "17:01").json()["salida"]
    # Quinta marca
    assert punch_at(client, monkeypatch, emp, "17:30").status_code == 409


def test_schedule_rules(client, monkeypatch, base):
    emp = base["emp"]
    assert punch_at(client, monkeypatch, emp, "08:20").json()["atraso"] is True
    # Almuerzo antes de hora
    r = punch_at(client, monkeypatch, emp, "12:40")
    assert r.status_code == 422 and "13:00" in r.json()["detail"]
    punch_at(client, monkeypatch, emp, "13:00")
    # Regreso a los 31 minutos: se registra y ya no se marca exceso de almuerzo
    assert punch_at(client, monkeypatch, emp, "13:31").json()["exceso_almuerzo"] is False
    # Salida antes de hora
    r = punch_at(client, monkeypatch, emp, "16:59")
    assert r.status_code == 422 and "17:00" in r.json()["detail"]


def test_no_lunch_goes_to_clock_out(client, monkeypatch, base):
    emp = base["emp"]
    punch_at(client, monkeypatch, emp, "08:00")
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 15, 0))
    assert client.get("/api/biometrico/hoy", headers=emp).json()["siguiente"] == "salida"
    assert punch_at(client, monkeypatch, emp, "17:00").json()["salida"]


def employee(client, admin_headers, area_id, rol_id, nombres="Luis", apellidos="Paz"):
    client.post("/api/users", json={
        "nombres": nombres, "apellidos": apellidos, "email": f"{nombres.lower()}@sae.gob.ec",
        "password": "secreta123", "id_area": area_id, "id_rol": rol_id,
    }, headers=admin_headers)
    return auth(client, f"{nombres.lower()}.{apellidos.lower()}", "secreta123")


def test_employee_sees_only_own_records(client, monkeypatch, admin_headers, base):
    punch_at(client, monkeypatch, base["emp"], "08:00")
    punch_at(client, monkeypatch, employee(client, admin_headers, base["area"]["id"], base["rol"]["id"]), "08:10")
    assert len(client.get("/api/biometrico", headers=admin_headers).json()) == 2
    mine = client.get("/api/biometrico", headers=base["emp"]).json()
    assert len(mine) == 1 and mine[0]["user"]["nombres"] == "Ana"


def test_without_active_schedule(client, monkeypatch, admin_headers):
    area = client.post("/api/areas", json={"nombre": "Inspección", "iniciales": "DAI"}, headers=admin_headers).json()
    rol = client.post("/api/roles", json={"role_name": "Técnico"}, headers=admin_headers).json()
    r = punch_at(client, monkeypatch, employee(client, admin_headers, area["id"], rol["id"]), "08:00")
    assert r.status_code == 409


def test_refresh_reused_instantly_keeps_sessions(client):
    from datetime import timedelta
    from app.routers import auth as auth_router

    client.post("/api/auth/login", data={"username": "admin", "password": "admin12345"})
    old = client.cookies.get("refresh_token")
    assert client.post("/api/auth/refresh").status_code == 200
    new_user = client.cookies.get("refresh_token")

    # Otra pestana manda el token anterior segundos despues: se acepta y no cierra nada
    client.cookies.set("refresh_token", old)
    assert client.post("/api/auth/refresh").status_code == 200

    # Pasada la gracia, reusar un token viejo si cierra todas las sesiones
    client.cookies.set("refresh_token", old)
    auth_router.REFRESH_REUSE_GRACE = timedelta(0)
    try:
        assert client.post("/api/auth/refresh").status_code == 401
        client.cookies.set("refresh_token", new_user)
        assert client.post("/api/auth/refresh").status_code == 401
    finally:
        auth_router.REFRESH_REUSE_GRACE = timedelta(seconds=30)


def test_clock_in_tolerance(client, monkeypatch, base):
    # Con 5 minutos de tolerancia (por defecto), 08:05 todavía es a tiempo
    assert punch_at(client, monkeypatch, base["emp"], "08:05").json()["atraso"] is False


def test_configurable_tolerance(client, monkeypatch, admin_headers, base):
    schedule = client.get("/api/horarios", headers=admin_headers).json()[0]
    client.put(f"/api/horarios/{schedule['id']}", json={**schedule, "minutos_tolerancia": 0}, headers=admin_headers)
    assert punch_at(client, monkeypatch, base["emp"], "08:01").json()["atraso"] is True


def test_automatic_clock_out(client, monkeypatch, admin_headers, base):
    emp = base["emp"]
    punch_at(client, monkeypatch, emp, "08:00")
    # Hasta las 17:05 todavía puede marcar la salida
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 17, 5))
    assert client.get("/api/biometrico/hoy", headers=emp).json()["siguiente"] == "salida"

    # Pasado el cierre, el sistema la pone a la hora del horario
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 17, 6))
    today = client.get("/api/biometrico/hoy", headers=emp).json()
    assert today["siguiente"] is None
    assert today["registro"]["salida"].endswith("17:00:00") and today["registro"]["salida_automatica"] is True

    # El admin puede corregirla
    record_id = today["registro"]["id"]
    assert client.put(f"/api/biometrico/{record_id}/salida", json={"salida": "07:00"}, headers=admin_headers).status_code == 422
    r = client.put(f"/api/biometrico/{record_id}/salida", json={"salida": "17:03"}, headers=admin_headers).json()
    assert r["salida"].endswith("17:03:00") and r["salida_automatica"] is False


def test_permissions_and_notifications(client, monkeypatch, admin_headers, base):
    emp = base["emp"]
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 10, 0))
    request_permission = lambda data, h=emp: ask(client, h, {"motivo": "Cita médica", **data})

    # Solo a futuro: un día posterior o una hora que aún no llega
    assert request_permission({"fecha": "2026-12-08"}).status_code == 422
    assert request_permission({"fecha": "2026-12-09"}).status_code == 422
    assert request_permission({"fecha": "2026-12-09", "hora_desde": "09:00", "hora_hasta": "11:00"}).status_code == 422
    missing_hour = {k: v for k, v in PERMISSION_FORM.items() if k != "hora_hasta"}
    assert client.post("/api/permisos", data={**missing_hour, "fecha": "2026-12-10"}, headers=emp).status_code == 422
    assert request_permission({"fecha": "2026-12-10", "hora_desde": "14:00", "hora_hasta": "09:00"}).status_code == 422
    assert request_permission({"fecha": "2026-12-09", "hora_desde": "15:00", "hora_hasta": "16:00"}).status_code == 200

    # Al generar el formato queda como borrador: solo lo ve el dueño y no se avisa a nadie
    assert len(client.get("/api/notificaciones", headers=admin_headers).json()) == 1
    draft = create_permission(client, emp, {"fecha": "2026-12-10", "motivo": "Cita médica"}).json()
    assert draft["estado"] == "pendiente" and draft["con_firma_solicitante"] is False
    assert draft["documento_nombre"] == "permiso_2026-12-10_ana.mora.pdf"
    assert len(client.get("/api/notificaciones", headers=admin_headers).json()) == 1
    assert all(x["id"] != draft["id"] for x in client.get("/api/permisos", headers=admin_headers).json())
    assert any(x["id"] == draft["id"] for x in client.get("/api/permisos", headers=emp).json())
    # Hasta que sube el PDF firmado no se puede aprobar
    assert approve(client, draft["id"], admin_headers).status_code == 409

    p = upload_signed(client, draft["id"], emp).json()
    assert p["estado"] == "pendiente" and p["con_firma_solicitante"] is True
    assert p["documento_firmado_nombre"] == "permiso_2026-12-10_ana.mora_firmado_solicitante.pdf"
    assert p["documento_nombre"] == "permiso_2026-12-10_ana.mora.pdf"

    # Al admin le llega la notificación
    items = client.get("/api/notificaciones", headers=admin_headers).json()
    assert len(items) == 2 and "Ana Mora" in items[0]["mensaje"] and not items[0]["leida"]
    client.post("/api/notificaciones/leidas", headers=admin_headers)
    assert all(n["leida"] for n in client.get("/api/notificaciones", headers=admin_headers).json())

    # El empleado no aprueba ni ve los de otros
    assert approve(client, p['id'], emp).status_code == 403
    assert client.get("/api/biometrico/dashboard", headers=admin_headers).json()["permisos_pendientes"] == 2
    r = approve(client, p['id'], admin_headers).json()
    assert r["estado"] == "aprobado" and r["revisor"]["nombres"] == "Administrador"
    assert r["con_firma_aprobador"] is True
    assert client.put(f"/api/permisos/{p['id']}/revisar", data={"aprobado": "false"}, headers=admin_headers).status_code == 409
    assert "aprobado" in client.get("/api/notificaciones", headers=emp).json()[0]["mensaje"]

    # Un admin no se aprueba a sí mismo
    own = request_permission({"fecha": "2026-12-11"}, admin_headers).json()
    assert approve(client, own['id'], admin_headers).status_code == 403
    assert len(client.get("/api/permisos", headers=emp).json()) == 2


def test_update_and_remove_permission(client, monkeypatch, admin_headers, base):
    emp = base["emp"]
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 10, 0))
    p = ask(client, emp, {"fecha": "2026-12-10", "motivo": "Trámite"}).json()
    edit = lambda data, h=emp: client.put(f"/api/permisos/{p['id']}", data={**PERMISSION_FORM, "fecha_fin": data.get("fecha", ""), **data}, headers=h)

    # Mientras está pendiente el dueño lo edita; al cambiar los datos se regenera el PDF y hay que firmarlo de nuevo
    r = edit({"fecha": "2026-12-11", "hora_desde": "08:00", "hora_hasta": "10:00", "motivo": "Trámite"})
    assert r.status_code == 200 and r.json()["hora_desde"] == "08:00:00" and r.json()["motivo"] == "Trámite"
    assert r.json()["con_firma_solicitante"] is False and r.json()["documento_firmado_nombre"] is None
    assert edit({"fecha": "2026-12-11", "motivo": "X" * 5}, admin_headers).status_code == 403
    assert edit({"fecha": "2026-12-01", "motivo": "Trámite"}).status_code == 422

    # Sin volver a subir el PDF firmado no se aprueba; ya revisado no se edita, pero sí se elimina
    assert approve(client, p['id'], admin_headers).status_code == 409
    upload_signed(client, p['id'], emp)
    assert edit({"fecha": "2026-12-12", "motivo": "Trámite"}, admin_headers).status_code == 403
    approve(client, p['id'], admin_headers)
    assert edit({"fecha": "2026-12-12", "motivo": "Trámite"}).status_code == 409
    assert client.delete(f"/api/permisos/{p['id']}", headers=emp).status_code == 204
    assert client.get("/api/permisos", headers=emp).json() == []

    # El admin elimina el de otro y al empleado le llega el aviso
    other = ask(client, emp, {"fecha": "2026-12-10", "motivo": "Trámite"}).json()
    assert client.delete(f"/api/permisos/{other['id']}", headers=admin_headers).status_code == 204
    assert "eliminó tu permiso" in client.get("/api/notificaciones", headers=emp).json()[0]["mensaje"]


def test_permission_pdfs(client, monkeypatch, admin_headers, base):
    emp = base["emp"]
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 10, 0))
    data = {"fecha": "2026-12-10", "motivo": "Trámite"}

    # Al crear solo se genera el PDF con los datos; el firmado lo sube el solicitante
    p = create_permission(client, emp, data).json()
    assert p["documento_nombre"] == "permiso_2026-12-10_ana.mora.pdf" and p["firmado_nombre"] is None
    assert p["con_firma_solicitante"] is False
    assert client.get(f"/api/permisos/{p['id']}/documento", headers=emp).content == b"%PDF-1.4 generado"
    assert client.get(f"/api/permisos/{p['id']}/documento-firmado", headers=emp).status_code == 404
    assert client.get(f"/api/permisos/{p['id']}/firmado", headers=emp).status_code == 404

    # No acepta un archivo que no es PDF ni que lo suba otra persona
    bad = {"archivo": ("foto.png", b"no soy un pdf", "image/png")}
    assert client.put(f"/api/permisos/{p['id']}/documento-firmado", files=bad, headers=emp).status_code == 422
    assert upload_signed(client, p['id'], admin_headers).status_code == 403

    uploaded = upload_signed(client, p['id'], emp).json()
    assert uploaded["estado"] == "pendiente" and uploaded["con_firma_solicitante"] is True
    assert uploaded["documento_firmado_nombre"] == "permiso_2026-12-10_ana.mora_firmado_solicitante.pdf"
    assert client.get(f"/api/permisos/{p['id']}/documento-firmado", headers=emp).content == SIGNED_REQUEST
    assert client.get(f"/api/permisos/{p['id']}/documento-firmado", headers=admin_headers).content == SIGNED_REQUEST

    # Aprobar exige subir un PDF; rechazar no
    assert client.put(f"/api/permisos/{p['id']}/revisar", data={"aprobado": "true"}, headers=admin_headers).status_code == 422
    r = approve(client, p['id'], admin_headers).json()
    assert r["estado"] == "aprobado" and r["firmado_nombre"] == "permiso_2026-12-10_ana.mora_firmado.pdf"
    assert r["con_firma_aprobador"] is True
    assert client.get(f"/api/permisos/{p['id']}/firmado", headers=emp).content == SIGNED_APPROVAL
    other = ask(client, emp, {**data, "fecha": "2026-12-11"}).json()
    assert client.put(f"/api/permisos/{other['id']}/revisar", data={"aprobado": "false"}, headers=admin_headers).json()["estado"] == "rechazado"

    # Otro empleado no descarga los PDF ajenos
    own = ask(client, admin_headers, data).json()
    assert client.get(f"/api/permisos/{own['id']}/documento", headers=emp).status_code == 403


def test_real_permission_pdf_contains_official_form(client, monkeypatch, admin_headers, base):
    """El generador llena la plantilla oficial y, si hay LibreOffice, devuelve un PDF de una página."""
    from datetime import date, time
    from types import SimpleNamespace

    user = SimpleNamespace(nombres="Ana", apellidos="Mora", username="ana.mora",
                           rol=SimpleNamespace(role_name="Analista de Laboratorio"),
                           area=SimpleNamespace(nombre="Dirección de Acreditación en Laboratorios"))
    permission = SimpleNamespace(
        user=user, cedula="1712640265", cargo="Analista de Laboratorio",
        direccion="Dirección de Acreditación en Laboratorios",
        fecha=date(2026, 12, 10), fecha_fin=date(2026, 12, 12),
        hora_desde=time(8, 0), hora_hasta=time(17, 0), tipo_permiso="citas_medicas",
        motivo="Cita médica", observaciones="Observación de prueba",
    )
    xlsx = permissions_pdf._fill_and_convert(permission)
    import openpyxl
    wb = openpyxl.load_workbook(BytesIO(xlsx))
    assert wb.sheetnames == ["ELECTRONICO"]
    ws = wb["ELECTRONICO"]
    assert ws["F3"].value == "1712640265" and ws["P3"].value == "Ana Mora"
    assert ws["D4"].value == "Analista de Laboratorio"
    assert ws["P4"].value == "Dirección de Acreditación en Laboratorios"
    assert str(ws["G5"].value).startswith("2026-12-10") and str(ws["S5"].value).startswith("2026-12-12")
    assert ws["C11"].value == "X" and ws["F11"].value is None
    assert ws["B14"].value == "Cita médica" and ws["B18"].value == "Observación de prueba"
    assert ws["D22"].value == "Ana Mora" and ws["P22"].value is None
    assert len(ws._images) == 1  # solo el logo de la plantilla; las firmas se hacen fuera

    import shutil
    if shutil.which("soffice") or shutil.which("libreoffice"):
        pdf = permissions_pdf._convert_to_pdf(xlsx)
        assert pdf.startswith(b"%PDF-") and len(pdf) > 10000


def test_clock_in_after_limit_rejected(client, monkeypatch, base):
    r = punch_at(client, monkeypatch, base["emp"], "17:06")
    assert r.status_code == 422 and "17:05" in r.json()["detail"]


def test_change_password(client, base):
    emp = base["emp"]
    r = client.post("/api/auth/password", json={"actual": "mala1234", "nueva": "nueva12345"}, headers=emp)
    assert r.status_code == 422
    assert client.post("/api/auth/password", json={"actual": "secreta123", "nueva": "nueva12345"}, headers=emp).status_code == 204
    assert client.post("/api/auth/login", data={"username": "ana.mora", "password": "secreta123"}).status_code == 401
    assert client.post("/api/auth/login", data={"username": "ANA.Mora", "password": "nueva12345"}).status_code == 200


def test_delete_notifications(client, monkeypatch, admin_headers, base):
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 10, 0))
    for day in ("2026-12-10", "2026-12-11", "2026-12-12"):
        ask(client, base["emp"], {"fecha": day, "motivo": "Trámite"})
    items = client.get("/api/notificaciones", headers=admin_headers).json()
    assert len(items) == 3

    # Una por una, y nadie borra las de otro
    assert client.delete(f"/api/notificaciones/{items[0]['id']}", headers=base["emp"]).status_code == 204
    assert len(client.get("/api/notificaciones", headers=admin_headers).json()) == 3
    client.delete(f"/api/notificaciones/{items[0]['id']}", headers=admin_headers)
    assert len(client.get("/api/notificaciones", headers=admin_headers).json()) == 2
    # Todas de una
    assert client.delete("/api/notificaciones", headers=admin_headers).status_code == 204
    assert client.get("/api/notificaciones", headers=admin_headers).json() == []


def test_push_subscription(client, admin_headers, base):
    sub = {"endpoint": "https://push.example.com/abc", "p256dh": "clave", "auth": "secreto"}
    assert client.get("/api/push/clave").json() == {"clave": None}  # en tests no hay llaves VAPID
    assert client.post("/api/push/suscripcion", json={**sub, "endpoint": "http://inseguro"}, headers=base["emp"]).status_code == 422
    assert client.post("/api/push/suscripcion", json=sub, headers=base["emp"]).status_code == 204
    # El mismo navegador pasa a otro usuario sin duplicarse
    assert client.post("/api/push/suscripcion", json=sub, headers=admin_headers).status_code == 204
    assert client.post("/api/push/baja", json={"endpoint": sub["endpoint"]}, headers=admin_headers).status_code == 204
    assert client.get("/api/notificaciones/stream").status_code == 401


def test_notices_close_when_permission_handled(client, monkeypatch, admin_headers, base):
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 10, 0))
    # Un segundo admin, para ver que la revisión de uno cierra el aviso del otro
    client.post("/api/users", json={
        "nombres": "Rosa", "apellidos": "Vera", "email": "rosa@sae.gob.ec", "username": "rosa",
        "password": "secreta123", "id_area": base["area"]["id"], "id_rol": base["rol"]["id"], "is_admin": True,
    }, headers=admin_headers)
    second_admin = auth(client, "rosa.vera", "secreta123")
    p = ask(client, base["emp"], {"fecha": "2026-12-10", "motivo": "Trámite"}).json()
    assert [n["leida"] for n in client.get("/api/notificaciones", headers=second_admin).json()] == [False]

    approve(client, p['id'], admin_headers)
    assert [n["leida"] for n in client.get("/api/notificaciones", headers=second_admin).json()] == [True]
    # Al empleado sí le llega la respuesta como nueva
    assert client.get("/api/notificaciones", headers=base["emp"]).json()[0]["leida"] is False

    # Si el empleado lo elimina, la respuesta también deja de salir como nueva
    client.delete(f"/api/permisos/{p['id']}", headers=base["emp"])
    assert all(n["leida"] for n in client.get("/api/notificaciones", headers=base["emp"]).json())


def test_area_manager_approves(client, monkeypatch, admin_headers, base):
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 10, 0))
    new_user = lambda u, area: client.post("/api/users", json={
        "nombres": u.title(), "apellidos": "Prueba", "email": f"{u}@sae.gob.ec", "username": u,
        "password": "secreta123", "id_area": area, "id_rol": base["rol"]["id"],
    }, headers=admin_headers).json()
    area = base["area"]
    manager = new_user("jefe", area["id"])
    manager_role = client.post("/api/roles", json={"role_name": "Director de área", "nivel": "jefatura"}, headers=admin_headers).json()
    other_area = client.post("/api/areas", json={"nombre": "Laboratorios", "iniciales": "DAL"}, headers=admin_headers).json()
    new_user("ajeno", other_area["id"])

    # Responsable inválido y válido
    area_data = {"nombre": area["nombre"], "iniciales": area["iniciales"]}
    assert client.put(f"/api/areas/{area['id']}", json={**area_data, "responsable_id": 9999}, headers=admin_headers).status_code == 422
    # Sin cargo de jefatura no puede ser responsable
    assert client.put(f"/api/areas/{area['id']}", json={**area_data, "responsable_id": manager["id"]}, headers=admin_headers).status_code == 422
    client.put(f"/api/users/{manager['id']}", json={"id_rol": manager_role["id"]}, headers=admin_headers)
    r = client.put(f"/api/areas/{area['id']}", json={**area_data, "responsable_id": manager["id"]}, headers=admin_headers).json()
    assert r["responsable"]["nombres"] == "Jefe"

    manager_h, outsider_h = auth(client, "jefe.prueba", "secreta123"), auth(client, "ajeno.prueba", "secreta123")
    p = ask(client, base["emp"], {"fecha": "2026-12-10", "motivo": "Trámite"}).json()
    # Al jefe del área le llega el aviso y lo ve en su lista; al de otra área no
    assert "pide permiso" in client.get("/api/notificaciones", headers=manager_h).json()[0]["mensaje"]
    assert client.get("/api/notificaciones", headers=outsider_h).json() == []
    assert [x["id"] for x in client.get("/api/permisos", headers=manager_h).json()] == [p["id"]]
    assert client.get("/api/permisos", headers=outsider_h).json() == []

    assert approve(client, p['id'], outsider_h).status_code == 403
    assert approve(client, p['id'], manager_h).json()["estado"] == "aprobado"
    # El jefe no aprueba el suyo
    own = ask(client, manager_h, {"fecha": "2026-12-11", "motivo": "Trámite"}).json()
    assert approve(client, own['id'], manager_h).status_code == 403

    # El Director Ejecutivo (nivel ejecutivo) recibe el aviso y aprueba el permiso del jefe, de cualquier área
    executive_role = client.post("/api/roles", json={"role_name": "Director Ejecutivo", "nivel": "ejecutivo"}, headers=admin_headers).json()
    executive_user = new_user("director", other_area["id"])
    client.put(f"/api/users/{executive_user['id']}", json={"id_rol": executive_role["id"]}, headers=admin_headers)
    executive_h = auth(client, "director.prueba", "secreta123")
    other = ask(client, manager_h, {"fecha": "2026-12-12", "motivo": "Trámite"}).json()
    assert any("Jefe" in n["mensaje"] for n in client.get("/api/notificaciones", headers=executive_h).json())
    assert len(client.get("/api/permisos", headers=executive_h).json()) == 3
    assert approve(client, other['id'], executive_h).json()["estado"] == "aprobado"


def test_delete_only_when_unused(client, monkeypatch, admin_headers, base):
    # Área y rol en uso no se eliminan; sin uso, sí
    assert client.delete(f"/api/areas/{base['area']['id']}", headers=admin_headers).status_code == 409
    assert client.delete(f"/api/roles/{base['rol']['id']}", headers=admin_headers).status_code == 409
    free = client.post("/api/areas", json={"nombre": "Análisis", "iniciales": "DAA"}, headers=admin_headers).json()
    assert client.delete(f"/api/areas/{free['id']}", headers=admin_headers).status_code == 204
    assert all(a["id"] != free["id"] for a in client.get("/api/areas", headers=admin_headers).json())

    # El horario activo no se elimina; uno inactivo, sí
    active = client.get("/api/horarios", headers=admin_headers).json()[0]
    assert client.delete(f"/api/horarios/{active['id']}", headers=admin_headers).status_code == 409
    spare = client.post("/api/horarios", json={**{k: active[k] for k in ("hora_ingreso", "almuerzo", "regreso_almuerzo", "salida")},
                                                "minutos_almuerzo": 30, "is_active": False}, headers=admin_headers).json()
    assert client.delete(f"/api/horarios/{spare['id']}", headers=admin_headers).status_code == 204

    # Empleado con marcaciones no se elimina; uno sin marcaciones (con un permiso pendiente), sí
    assert punch_at(client, monkeypatch, base["emp"], "08:00").status_code == 200
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 10, 0))
    emp_id = client.get("/api/auth/me", headers=base["emp"]).json()["id"]
    assert client.delete(f"/api/users/{emp_id}", headers=admin_headers).status_code == 409
    new = client.post("/api/users", json={
        "nombres": "Temporal", "apellidos": "Prueba", "email": "tmp@sae.gob.ec", "username": "tmp",
        "password": "secreta123", "id_area": base["area"]["id"], "id_rol": base["rol"]["id"],
    }, headers=admin_headers).json()
    ask(client, auth(client, "temporal.prueba", "secreta123"), {"fecha": "2026-12-10", "motivo": "Trámite"})
    assert client.delete(f"/api/users/{new['id']}", headers=admin_headers).status_code == 204
    assert client.get(f"/api/users/{new['id']}", headers=admin_headers).status_code == 404
    me = client.get("/api/auth/me", headers=admin_headers).json()["id"]
    assert client.delete(f"/api/users/{me}", headers=admin_headers).status_code == 409


def test_username_from_name(client, admin_headers, base):
    new = lambda n, a, area: client.post("/api/users", json={
        "nombres": n, "apellidos": a, "email": f"{n.split()[0].lower()}{len(a)}x@sae.gob.ec",
        "password": "secreta123", "id_area": area, "id_rol": base["rol"]["id"],
    }, headers=admin_headers).json()
    area = base["area"]["id"]
    first = new("Lánder Xavier", "López Peña", area)
    assert first["username"] == "lander.lopez"
    # Mismo nombre: se numera
    assert new("Lander", "Lopez", area)["username"] == "lander.lopez2"
    # Cambiar de área no cambia el usuario
    other = client.post("/api/areas", json={"nombre": "Certificación", "iniciales": "DAC"}, headers=admin_headers).json()
    r = client.put(f"/api/users/{first['id']}", json={"id_area": other["id"]}, headers=admin_headers).json()
    assert r["username"] == "lander.lopez"
    assert auth(client, "Lander.Lopez", "secreta123")


def test_admin_account_cannot_punch(client, admin_headers):
    assert client.post("/api/biometrico/timbrar", json={"lugar": "oficina"}, headers=admin_headers).status_code == 403


def test_admin_keeps_username(client, admin_headers, base):
    me = client.get("/api/auth/me", headers=admin_headers).json()
    r = client.put(f"/api/users/{me['id']}", json={"id_area": base["area"]["id"]}, headers=admin_headers).json()
    assert r["username"] == "admin"


def test_automatic_lunch_return(client, monkeypatch, admin_headers, base):
    # Horario base: almuerzo desde 13:00, regreso hasta 14:00, 30 min, cierre 5 min
    emp = base["emp"]
    punch_at(client, monkeypatch, emp, "08:00")
    punch_at(client, monkeypatch, emp, "13:10")
    # Antes del límite (14:05) sigue en almuerzo
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 14, 5))
    assert client.get("/api/biometrico/hoy", headers=emp).json()["registro"]["regreso_almuerzo"] is None
    # Pasado el límite el sistema pone el regreso a los 30 min permitidos y lo siguiente es la salida
    r = punch_at(client, monkeypatch, emp, "17:00").json()
    assert r["regreso_almuerzo"].endswith("13:40:00") and r["regreso_automatico"] and not r["exceso_almuerzo"]
    assert r["salida"].endswith("17:00:00") and not r["salida_automatica"]


def test_activities_on_clock_out(client, monkeypatch, admin_headers, base):
    emp = base["emp"]
    punch_at(client, monkeypatch, emp, "08:00")
    # Sin actividades o pasándose de 8 h no deja marcar la salida
    assert punch_at(client, monkeypatch, emp, "17:00", actividades=[]).status_code == 422
    two = [{"descripcion": "Inspección", "horas": 5}, {"descripcion": "Informe", "horas": 3.5}]
    assert punch_at(client, monkeypatch, emp, "17:00", actividades=two).status_code == 422
    two[1]["horas"] = 3
    two[0].update({"productos_entregados": 4, "anexos": " Informe N.º 12 "})
    r = punch_at(client, monkeypatch, emp, "17:00", actividades=two)
    assert r.status_code == 200 and [a["horas"] for a in r.json()["actividades"]] == [5, 3]
    first, second = r.json()["actividades"]
    assert first["productos_entregados"] == 4 and first["anexos"] == "Informe N.º 12"
    assert second["productos_entregados"] is None and second["anexos"] is None
    # Los campos opcionales se validan si vienen
    bad = [{"descripcion": "Inspección", "horas": 8, "productos_entregados": -1}]
    assert client.post(f"/api/biometrico/{r.json()['id']}/actividades", json={"actividades": bad}, headers=emp).status_code == 422
    bad = [{"descripcion": "Inspección", "horas": 8, "anexos": "x" * 301}]
    assert client.post(f"/api/biometrico/{r.json()['id']}/actividades", json={"actividades": bad}, headers=emp).status_code == 422
    # El admin ve las actividades de todos; otro empleado no las ve
    assert len(client.get("/api/biometrico/actividades", headers=admin_headers).json()) == 1
    other = employee(client, admin_headers, base["area"]["id"], base["rol"]["id"])
    assert client.get("/api/biometrico/actividades", headers=other).json() == []


def test_permission_hours_reduce_activity_hours(client, monkeypatch, admin_headers, base):
    emp = base["emp"]
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 8, 9, 0))
    p = ask(client, emp, {"fecha": "2026-12-09", "hora_desde": "14:00", "hora_hasta": "16:30", "motivo": "Cita médica"}).json()
    approve(client, p['id'], admin_headers)
    punch_at(client, monkeypatch, emp, "08:00")
    assert client.get("/api/biometrico/hoy", headers=emp).json()["horas_actividades"] == 5.5
    assert punch_at(client, monkeypatch, emp, "17:00").status_code == 422
    assert punch_at(client, monkeypatch, emp, "17:00", actividades=[{"descripcion": "Informe", "horas": 5.5}]).status_code == 200


def test_admin_cannot_fix_own_clock_out(client, monkeypatch, admin_headers, base):
    rosa = {"nombres": "Rosa", "apellidos": "Vera", "email": "rosa@sae.gob.ec", "password": "secreta123",
            "id_area": base["area"]["id"], "id_rol": base["rol"]["id"], "is_admin": True}
    client.post("/api/users", json=rosa, headers=admin_headers)
    rosa_h = auth(client, "rosa.vera", "secreta123")
    rec = punch_at(client, monkeypatch, rosa_h, "08:00").json()
    assert client.put(f"/api/biometrico/{rec['id']}/salida", json={"salida": "17:00"}, headers=rosa_h).status_code == 403
    assert client.put(f"/api/biometrico/{rec['id']}/salida", json={"salida": "17:00"}, headers=admin_headers).status_code == 200


def test_auto_clock_out_leaves_activities_pending(client, monkeypatch, admin_headers, base):
    from datetime import date
    from app import models
    monkeypatch.setattr(models, "ACTIVITIES_SINCE", date(2026, 12, 1))
    monkeypatch.setattr(services, "ACTIVITIES_SINCE", date(2026, 12, 1))
    emp = base["emp"]
    rec = punch_at(client, monkeypatch, emp, "08:00").json()
    # Al día siguiente la jornada ya se cerró sola: queda pendiente y le llega un aviso
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 10, 8, 0))
    today = client.get("/api/biometrico/hoy", headers=emp).json()
    assert [p["registro"]["id"] for p in today["pendientes"]] == [rec["id"]]
    notices = client.get("/api/notificaciones", headers=emp).json()
    assert notices[0]["biometrico_id"] == rec["id"] and not notices[0]["leida"]
    url = f"/api/biometrico/{rec['id']}/actividades"
    assert client.post(url, json={"actividades": []}, headers=emp).status_code == 422
    r = client.post(url, json={"actividades": DAY_WORK}, headers=emp).json()
    assert r["actividades_pendientes"] is False
    assert client.get("/api/biometrico/hoy", headers=emp).json()["pendientes"] == []
    assert client.get("/api/notificaciones", headers=emp).json()[0]["leida"]
    # Ya completas, se pueden corregir mientras sea el mismo mes
    assert client.post(url, json={"actividades": DAY_WORK}, headers=emp).status_code == 200


def test_missed_day_and_edit_activities(client, monkeypatch, admin_headers, base):
    emp = base["emp"]
    work = [{"descripcion": "Informe de inspección", "horas": 8}]
    # Hoy (09/12) se timbra normal y luego se corrigen las actividades del mes
    rec = punch_at(client, monkeypatch, emp, "08:00").json()
    for hhmm in ("13:00", "13:20", "17:00"):
        punch_at(client, monkeypatch, emp, hhmm)
    r = client.post(f"/api/biometrico/{rec['id']}/actividades", json={"actividades": work}, headers=emp)
    assert r.status_code == 200 and r.json()["actividades"][0]["descripcion"] == "Informe de inspección"

    missed = lambda fecha, h=emp: client.post("/api/biometrico/sin-timbrar", json={
        "fecha": fecha, "actividades": work}, headers=h)
    assert missed("2026-12-09").status_code == 422   # hoy se timbra
    assert missed("2026-12-06").status_code == 422   # domingo
    assert missed("2026-10-01").status_code == 422   # más de 31 días
    assert missed("2026-12-07", admin_headers).status_code == 403
    day = missed("2026-12-07").json()
    assert day["sin_timbrar"] and day["estado"] == "por_aprobar" and day["ingreso"] is None
    assert missed("2026-12-07").status_code == 409   # ya existe
    # Sale en Actividades y le llega el aviso al admin
    assert any(d["id"] == day["id"] for d in client.get("/api/biometrico/actividades", headers=admin_headers).json())
    assert "sin timbrar" in client.get("/api/notificaciones", headers=admin_headers).json()[0]["mensaje"]

    # El propio empleado no se aprueba; el admin sí
    assert client.put(f"/api/biometrico/{day['id']}/revisar", json={"aprobado": True}, headers=emp).status_code == 403
    r = client.put(f"/api/biometrico/{day['id']}/revisar", json={"aprobado": True}, headers=admin_headers).json()
    assert r["estado"] == "aprobado" and r["revisor"]["nombres"] == "Administrador"
    assert client.put(f"/api/biometrico/{day['id']}/revisar", json={"aprobado": False}, headers=admin_headers).status_code == 409

    # Un día del mes anterior ya no se edita
    old = missed("2026-11-30").json()
    assert client.post(f"/api/biometrico/{old['id']}/actividades", json={"actividades": work}, headers=emp).status_code == 409


def test_activity_hours_follow_permissions(client, monkeypatch, admin_headers, base):
    """El máximo de horas de actividades descuenta solo los permisos aprobados de ese día y de esa persona."""
    emp = base["emp"]
    at = lambda d, h=10: monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, d, h, 0))
    hours = lambda fecha, h=emp: client.get("/api/biometrico/horas-actividades", params={"fecha": fecha}, headers=h).json()["horas"]
    request = lambda data, h=emp: ask(client, h, {"motivo": "Trámite", **data}).json()
    approve_p = lambda p: approve(client, p["id"], admin_headers)
    work = lambda *hs: [{"descripcion": f"Tarea {i}", "horas": h} for i, h in enumerate(hs)]

    at(1)
    assert hours("2026-12-02") == 8  # sin permisos
    # 02/12: uno de 2 h aprobado, uno de 1 h pendiente y uno rechazado -> solo cuenta el aprobado
    approve_p(request({"fecha": "2026-12-02", "hora_desde": "08:00", "hora_hasta": "10:00"}))
    request({"fecha": "2026-12-02", "hora_desde": "15:00", "hora_hasta": "16:00"})
    rejected = request({"fecha": "2026-12-02", "hora_desde": "11:00", "hora_hasta": "12:00"})
    client.put(f"/api/permisos/{rejected['id']}/revisar", data={"aprobado": "false"}, headers=admin_headers)
    assert hours("2026-12-02") == 6
    # 03/12: dos aprobados (2 h + 1,5 h) se suman; minutos sueltos se redondean
    approve_p(request({"fecha": "2026-12-03", "hora_desde": "08:00", "hora_hasta": "10:00"}))
    approve_p(request({"fecha": "2026-12-03", "hora_desde": "15:00", "hora_hasta": "16:30"}))
    assert hours("2026-12-03") == 4.5
    approve_p(request({"fecha": "2026-12-07", "hora_desde": "08:00", "hora_hasta": "09:20"}))
    assert hours("2026-12-07") == 6.67
    # 04/12: jornada completa -> 0; un permiso más largo que la jornada tampoco baja de 0
    approve_p(request({"fecha": "2026-12-04", "hora_desde": "08:00", "hora_hasta": "17:00"}))
    assert hours("2026-12-04") == 0
    approve_p(request({"fecha": "2026-12-08", "hora_desde": "07:00", "hora_hasta": "18:00"}))
    assert hours("2026-12-08") == 0
    # Los permisos de otra persona no cuentan
    assert hours("2026-12-02", admin_headers) == 8

    # Registrar y editar respetan ese máximo
    at(9)
    missed = lambda fecha, acts: client.post("/api/biometrico/sin-timbrar", json={"fecha": fecha, "actividades": acts}, headers=emp)
    r = missed("2026-12-02", work(4, 3))
    assert r.status_code == 422 and "6 h" in r.json()["detail"]
    day = missed("2026-12-02", work(4, 2)).json()
    edit = lambda acts: client.post(f"/api/biometrico/{day['id']}/actividades", json={"actividades": acts}, headers=emp)
    assert edit(work(6.25)).status_code == 422
    assert edit(work(3, 3)).status_code == 200
    assert edit(work(5)).status_code == 200      # puede quedar por debajo del máximo
    assert edit([]).status_code == 422           # pero no vacío
    assert missed("2026-12-03", work(4.5)).status_code == 201
    assert missed("2026-12-07", work(6.5)).status_code == 201   # 6,67 h disponibles
    assert missed("2026-12-04", work(1)).status_code == 422     # día completo: no se registra
    assert missed("2026-12-08", work(1)).status_code == 422


def test_monthly_activity_report(client, monkeypatch, admin_headers, base):
    from io import BytesIO

    import openpyxl

    emp = base["emp"]
    punch_at(client, monkeypatch, emp, "08:00")
    for hhmm in ("13:00", "13:20", "17:00"):
        punch_at(client, monkeypatch, emp, hhmm)
    monkeypatch.setattr(services, "local_now", lambda: datetime(2026, 12, 9, 10, 0))
    missed = client.post("/api/biometrico/sin-timbrar", json={
        "fecha": "2026-12-08", "lugar": "domicilio",
        "actividades": [
            {"descripcion": "Revisión de expedientes", "horas": 5, "productos_entregados": 4, "anexos": "Informe N.º 12"},
            {"descripcion": "Elaboración de informe", "horas": 3},
        ],
    }, headers=emp)
    assert missed.status_code == 201

    # Cada empleado ve solo su nombre para el reporte; el admin, a todos los activos
    assert [u["nombres"] for u in client.get("/api/biometrico/usuarios-actividades", headers=emp).json()] == ["Ana"]
    admin_users = [u["nombres"] for u in client.get("/api/biometrico/usuarios-actividades", headers=admin_headers).json()]
    assert "Ana" in admin_users and "Administrador" not in admin_users

    r = client.get("/api/biometrico/reporte-mensual", params={"mes": "2026-12"}, headers=emp)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert "reporte-actividades-ana.mora-2026-12.xlsx" in r.headers["content-disposition"]
    ws = openpyxl.load_workbook(BytesIO(r.content)).active
    assert ws.title == "diciembre"
    assert ws["C5"].value == "Ana Mora" and ws["C6"].value == "Diciembre 2026"
    descriptions = [ws.cell(row=row, column=3).value for row in range(1, ws.max_row + 1)]
    hours = [ws.cell(row=row, column=6).value for row in range(1, ws.max_row + 1)]
    assert "Revisión de expedientes" in descriptions and "Elaboración de informe" in descriptions
    assert 5 in hours and 3 in hours
    products = [ws.cell(row=row, column=4).value for row in range(1, ws.max_row + 1)]
    annexes = [ws.cell(row=row, column=5).value for row in range(1, ws.max_row + 1)]
    assert 4 in products and "Informe N.º 12" in annexes
    assert "Semana 1" in [ws.cell(row=row, column=1).value for row in range(1, ws.max_row + 1)]
    assert any("08/12/2026" in str(ws.cell(row=row, column=2).value) for row in range(1, ws.max_row + 1))
    footer = [ws.cell(row=row, column=col).value for row in range(1, ws.max_row + 1) for col in range(1, 8)]
    assert "Elaborado por:" in footer and "Aprobado por:" in footer
    assert "Responsable de UTIC" not in footer and "Director Ejecutivo" not in footer
    assert ws.max_row == int(str(ws.print_area).rsplit("$", 1)[-1])

    # Validación del mes y permiso: un empleado no descarga el reporte de otro; el admin sí
    assert client.get("/api/biometrico/reporte-mensual", params={"mes": "2026-13"}, headers=emp).status_code == 422
    other = employee(client, admin_headers, base["area"]["id"], base["rol"]["id"], "Luis", "Paz")
    emp_id = client.get("/api/auth/me", headers=emp).json()["id"]
    other_id = client.get("/api/auth/me", headers=other).json()["id"]
    assert client.get("/api/biometrico/reporte-mensual", params={"mes": "2026-12", "user_id": emp_id}, headers=other).status_code == 403
    assert client.get("/api/biometrico/reporte-mensual", params={"mes": "2026-12", "user_id": other_id}, headers=emp).status_code == 403
    assert client.get("/api/biometrico/reporte-mensual", params={"mes": "2026-12", "user_id": emp_id}, headers=admin_headers).status_code == 200
