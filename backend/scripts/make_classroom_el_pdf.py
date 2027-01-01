"""Builds the DRAFT Greek notes for classroom mode (frontend/public/class/classroom_el_DRAFT.pdf). Written mostly by an AI coding assistant (Anthropic Claude).

No teacher has reviewed or tried it; it says DRAFT on the page and in the file name. The questions are quoted in English, as the app shows them.

    python backend/scripts/make_classroom_el_pdf.py
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import pdf_stamps  # noqa: E402

OUT = ROOT / "frontend" / "public" / "class" / "classroom_el_DRAFT.pdf"

HTML = """<!doctype html><html lang='el'><meta charset='utf-8'><title>HIPPARCHUS: λειτουργία τάξης (DRAFT)</title>
<style>@page{size:A4;margin:10mm}body{font:10pt/1.3 'Noto Sans','DejaVu Sans',sans-serif}h1{font-size:17pt;margin:0 0 4pt}h2{font-size:11pt;margin:6pt 0 2pt}
li{margin-bottom:1pt}table{border-collapse:collapse;font-size:9pt}th,td{text-align:left;padding:1pt 8pt 1pt 0;vertical-align:top}.d{border:2px dashed;padding:4pt 8pt;font-weight:700}.s{font-size:9pt}</style>
<p class='d'>DRAFT · Πρόχειρο. Δεν το έχει ελέγξει ούτε δοκιμάσει εκπαιδευτικός.</p>
<h1>Άλλαξε πράγματι αυτό το άστρο; Δραστηριότητα 15 λεπτών</h1>
<p>Για μαθητές περίπου 14 ετών και πάνω. Ένα κινητό ή υπολογιστής ανά μαθητή ή ανά ζευγάρι. Χωρίς λογαριασμούς, ονόματα ή εγκατάσταση.
Το HIPPARCHUS είναι μαθητικό έργο και όχι προϊόν της NASA. Η εφαρμογή είναι στα αγγλικά.</p>
<h2>Ο εκπαιδευτικός</h2>
<ol>
<li>Ανοίγει την εφαρμογή, στο κάτω μέρος της σελίδας πατά <b>Classroom mode</b> και μετά <b>I am the teacher: start a class</b>.</li>
<li>Γράφει στον πίνακα τον κωδικό των 6 χαρακτήρων. Κρατά τη δική του οθόνη ανοιχτή: ανανεώνεται μόνη της.</li>
</ol>
<h2>Οι μαθητές</h2>
<ol>
<li>Ανοίγουν την ίδια σελίδα, γράφουν τον κωδικό και πατούν <b>Join</b>.</li>
<li><b>Ερώτηση πριν:</b> «Two pictures of one place differ. What do you need before you call it a change?» (Δύο εικόνες του ίδιου σημείου διαφέρουν. Τι χρειάζεσαι για να το πεις αλλαγή;)</li>
<li><b>Ψήφος:</b> δύο πραγματικές εικόνες του RW Aurigae με 2 λεπτά διαφορά. Άλλαξε το άστρο;</li>
<li><b>Απάντηση με αιτία:</b> οι δύο εικόνες δεν μπορούν να το δείξουν, γιατί βλέπουν το άστρο σε διαφορετικό μήκος κύματος.</li>
<li><b>Ερώτηση μετά:</b> η ίδια με την ερώτηση πριν.</li>
</ol>
<h2>Συζήτηση (5 λεπτά)</h2>
<ul>
<li>Αν οι εικόνες δεν μπορούν να δείξουν αλλαγή, σημαίνει ότι το άστρο έμεινε ίδιο; (Όχι.)</li>
<li>Γιατί η φωτεινότητα ενός άστρου εξαρτάται από το χρώμα στο οποίο το κοιτάμε;</li>
<li>Πότε ένα εργαλείο κάνει καλά να πει «δεν μπορώ να το συγκρίνω»;</li>
</ul>
<h2>Λεξιλόγιο: 10 όροι της εφαρμογής</h2>
<table>
<tr><th>SPHEREx</th><td>τηλεσκόπιο της NASA που φωτογραφίζει τον ουρανό σε υπέρυθρο φως</td></tr>
<tr><th>infrared</th><td>υπέρυθρο: φως που το μάτι μας δεν βλέπει</td></tr>
<tr><th>wavelength</th><td>μήκος κύματος: το «χρώμα» του φωτός</td></tr>
<tr><th>pixel</th><td>μία μικρή τετράγωνη κουκκίδα της εικόνας</td></tr>
<tr><th>brightness</th><td>φωτεινότητα: πόσο φως φτάνει από το άστρο</td></tr>
<tr><th>saturated</th><td>κορεσμένο: το pixel γέμισε και δεν μετρά άλλο φως</td></tr>
<tr><th>calibration</th><td>βαθμονόμηση: η ρύθμιση της κλίμακας της κάμερας</td></tr>
<tr><th>noise</th><td>θόρυβος: τυχαίες διαφορές που δεν οφείλονται στο άστρο</td></tr>
<tr><th>evidence</th><td>στοιχεία: οι μετρήσεις πάνω στις οποίες στηρίζεται η απάντηση</td></tr>
<tr><th>discovery</th><td>ανακάλυψη: κάτι νέο που έχει επιβεβαιωθεί</td></tr>
</table>
<p class='s'>Το λεξιλόγιο περιμένει έλεγχο από την ομάδα.</p>
<h2>Τι κρατά ο διακομιστής</h2>
<p>Μόνο τον τυχαίο κωδικό και πόσες φορές επιλέχθηκε κάθε απάντηση. Τα διαγράφει μετά από 24 ώρες ή όταν επανεκκινηθεί. Ποσοστά εμφανίζονται από 10 απαντήσεις και πάνω.</p>
<p class='s'>Μια διαφορά ανάμεσα στην ερώτηση πριν και μετά σε μία τάξη δεν αποδεικνύει ότι η δραστηριότητα διδάσκει κάτι. Ο φυλλομετρητής κάθε μαθητή θυμάται πόσο προχώρησε, ώστε μια ανανέωση να μη μετρήσει δύο φορές· αυτό δεν εμποδίζει κάποιον που θέλει να ψηφίσει ξανά.
Δεδομένα: SPHEREx μέσω NASA/IPAC IRSA. Ομάδα AETHENOVA.</p></html>"""


def build() -> Path:
    chrome = next(p for p in (shutil.which(c) for c in ("google-chrome", "chromium", "chromium-browser")) if p)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        page = Path(d) / "c.html"
        page.write_text(HTML, encoding="utf-8")
        subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={OUT}", page.as_uri()], check=True, capture_output=True, timeout=120)
    pdf_stamps.blank(OUT)
    return OUT


if __name__ == "__main__":
    print(build())
