import importlib.util, sys
spec = importlib.util.spec_from_file_location("curve", str(__import__("pathlib").Path(__file__).parents[1] / "custom_components/aquarium_light/curve.py"))
c = importlib.util.module_from_spec(spec); sys.modules["curve"]=c; spec.loader.exec_module(c)
P = {"Normal": {"15:00": 1, "17:00": 153, "18:30": 190, "20:00": 153, "22:00": 0},
     "Entretien": {"00:00": 255, "23:59": 255},
     "Anti-algues": {"16:00": 1, "17:30": 100, "19:30": 100, "21:00": 0}}
P = c.validate_profiles(P)
def at(prof, hms):
    h,m,s = map(int, hms.split(":"))
    r = c.compute(c.profile_points(P[prof]), h*3600+m*60+s)
    return r.brightness, round(r.exact,3)
for prof, t in [("Normal","03:00:00"),("Normal","14:59:59"),("Normal","15:00:00"),("Normal","16:00:00"),
                ("Normal","16:00:01"),("Normal","17:45:00"),("Normal","18:30:00"),("Normal","21:00:00"),
                ("Normal","22:00:00"),("Normal","23:30:00"),("Entretien","23:59:30"),("Entretien","12:00:00"),
                ("Anti-algues","18:00:00"),("Anti-algues","20:15:00"),("Anti-algues","10:00:00")]:
    print(prof, t, at(prof, t))
for bad in ['{"x": {"25:00": 1}}', '{"x": {"10:00": 300}}', '{"x": {}}', '{}', '{"x": {"7:00":1,"07:00":2}}', '{"x": {"10:00": true}}']:
    import json
    try: c.validate_profiles(json.loads(bad)); print("PAS D'ERREUR", bad)
    except c.ProfileError as e: print(bad, "->", e.code, e.detail)
