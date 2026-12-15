# Kiturile ghidate

O variantă a kiturilor de pornire în care **aproape tot proiectul e deja scris și rulează**: datele, simularea, controllerul MAPE-K, experimentele, figurile și un simulator vizual. Rămân câte **două exerciții** pe temă, chiar inima ei, fiecare cu un ghid `.md`, comentarii pas cu pas în cod, teste și un simulator care vă arată rezultatul în browser imediat ce salvați.

| Tema | Kitul | Exercițiul 1 | Exercițiul 2 |
|---|---|---|---|
| P1. Trafic cu automate celulare | `P1_trafic_automate_celulare` | regulile de mișcare (NaSch, VDR, slow-to-start) | decizia controllerului (praguri cu histerezis, regula pe tronson) |
| P2. Algoritm genetic pentru portofoliu | `P2_algoritm_genetic_portofoliu` | algoritmul genetic (fitness, turnir, încrucișare, mutație, elitism) | detecția schimbării (santinele) și hipermutația |
| P3. Toleranță la defectare | `P3_toleranta_retea_mobilitate` | ruta de rezervă (drum fără străzi comune) | recuperarea pe niveluri (rezervă, drum nou, prioritare) |
| P4. Frecvența transportului public | `P4_frecventa_transport_public` | regula simplă (mută curse în bugetul de ore-vehicul) | alocarea genetică (costul și repararea la buget) |

## Cum porniți

Ca la kiturile obișnuite (vedeți `README.md` din folderul de resurse), doar că porniți din folderul ăsta. Exemplu pentru P3:

```bash
cp -r SADA_resurse_studenti/kituri_ghidate/P3_toleranta_retea_mobilitate repo_nostru
cd repo_nostru
git init && git add -A && git commit -m "Kitul ghidat P3"
bash setup/setup.sh                 # Windows: powershell -ExecutionPolicy Bypass -File setup\setup.ps1
source .venv/bin/activate           # Windows: .\.venv\Scripts\Activate.ps1
python arata.py 1                   # simulatorul; lăsați-l pornit
```

Resursele (datele, scripturile, vizualizarea) sunt deja instalate în kiturile ghidate: nu mai rulați `instaleaza.py`.

Apoi deschideți `EXERCITII/README.md` din kit. Acolo găsiți ordinea exercițiilor, comenzile simulatorului și cum verificați că ați terminat.

## Kitul obișnuit sau cel ghidat?

Le decide cadrul didactic. Kitul obișnuit (`kituri/`) lasă de scris tot proiectul. Cel ghidat concentrează munca pe cele două piese care țin de tema voastră, iar restul vi-l dă gata, ca să aveți timp de experimente și de raport.
