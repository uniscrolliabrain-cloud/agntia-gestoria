# Vuelve a comprobar cada 40 minutos la conexión entre la gestoría y su Odoo.
import json, os, time, urllib.error, urllib.request

BASE = f"http://gestoria:8010/api/companies/{os.environ['EMPRESA']}/integrations/odoo"


def pide(path, body=None):
    r = urllib.request.Request(BASE + path, None if body is None else json.dumps(body).encode(),
                               {"Authorization": "Bearer " + os.environ["GESTORIA_OWNER_TOKEN"], "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=90) as x:
        return json.load(x)


while True:
    espera = 2400
    try:
        estado = pide("/health")
        visto = pide("/connections/validate", {"revision": estado["revision"], "confirm_fiscal_identity": True, "notes": os.environ["MOTIVO"]})
        print("conexión:", visto["state"], flush=True)
    except urllib.error.HTTPError as e:
        print("no se ha podido comprobar:", e.code, flush=True); espera = 120
    except Exception as e:
        print("no se ha podido comprobar:", type(e).__name__, flush=True); espera = 60
    time.sleep(espera)
