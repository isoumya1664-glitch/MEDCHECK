
import re
import json
import cv2
import numpy as np
from rapidfuzz import fuzz
from easyocr import Reader
from PIL import Image
from datetime import datetime

with open("medicines.json", "r", encoding="utf-8") as f:
    MEDS = json.load(f)


OCR = Reader(["en"], gpu=False)  

def run_ocr(image_path):
    img = cv2.imread(image_path)
   
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
   
    results = OCR.readtext(gray)
    lines = [t for (_, t, _) in results]
    
    lines = [re.sub(r'[^A-Za-z0-9/:\- \.]', ' ', line).strip() for line in lines if line.strip()]
    return lines


def extract_fields(lines):
    text = " ".join(lines).lower()

    
    best_name = None
    best_name_score = 0
    for med in MEDS:
        score = fuzz.partial_ratio(med["name"].lower(), text)
        if score > best_name_score:
            best_name_score = score
            best_name = med["name"]

    best_salt = None
    best_salt_score = 0
    for med in MEDS:
        score = fuzz.partial_ratio(med["salt"].lower(), text)
        if score > best_salt_score:
            best_salt_score = score
            best_salt = med["salt"]

    best_mfg = None
    best_mfg_score = 0
    for med in MEDS:
        score = fuzz.partial_ratio(med["manufacturer"].lower(), text)
        if score > best_mfg_score:
            best_mfg_score = score
            best_mfg = med["manufacturer"]


    batch = None
    match = re.search(r'\b[A-Z]{1,3}[0-9]{3,6}\b', " ".join(lines).upper())
    if match:
        batch = match.group(0)


    exp = None
    match = re.search(r'\b(0[1-9]|1[0-2])[/\-](\d{2}|\d{4})\b', " ".join(lines))
    if match:
        exp = match.group(0)

    return {
        "raw_lines": lines,
        "text": text,
        "name_candidate": best_name,
        "name_score": best_name_score,
        "salt_candidate": best_salt,
        "salt_score": best_salt_score,
        "mfg_candidate": best_mfg,
        "mfg_score": best_mfg_score,
        "batch": batch,
        "exp": exp
    }

def verify_extracted(fields):

    med_choice = None
    for med in MEDS:
        nm_score = fuzz.partial_ratio(med["name"].lower(), fields["text"])
        salt_score = fuzz.partial_ratio(med["salt"].lower(), fields["text"])
        if nm_score >= fields["name_score"] or salt_score >= fields["salt_score"]:
            
            if med_choice is None:
                med_choice = (med, nm_score + salt_score)
            else:
                if (nm_score + salt_score) > med_choice[1]:
                    med_choice = (med, nm_score + salt_score)

    if med_choice is None:
      
        best = None
        best_score = -1
        for med in MEDS:
            score = fuzz.partial_ratio(med["name"].lower(), fields["name_candidate"].lower())
            if score > best_score:
                best = med
                best_score = score
        med_choice = (best, best_score)

    med = med_choice[0]

   
    results = {}
    results["db_med"] = med
    results["name_match_score"] = fuzz.partial_ratio(med["name"].lower(), fields["text"])
    results["salt_match_score"] = fuzz.partial_ratio(med["salt"].lower(), fields["text"])
    results["mfg_match_score"] = fuzz.partial_ratio(med["manufacturer"].lower(), fields["text"])

  
    batch_valid = False
    if fields["batch"]:
        pat = med.get("batch_pattern")
        if pat and re.fullmatch(pat, fields["batch"], flags=re.IGNORECASE):
            batch_valid = True

    
    exp_valid = None
    if fields["exp"]:
       
        m = re.search(r'(0[1-9]|1[0-2])[/\-](\d{2,4})', fields["exp"])
        if m:
            mm = int(m.group(1))
            yy = m.group(2)
            if len(yy) == 2:
                yy = int("20" + yy)
            else:
                yy = int(yy)
         
            try:
                exp_date = datetime(yy, mm, 1)
                now = datetime.now()
                exp_valid = exp_date > now
            except:
                exp_valid = None


    score = 0
    score += min(results["name_match_score"], 100) * 0.4
    score += min(results["salt_match_score"], 100) * 0.3
    score += min(results["mfg_match_score"], 100) * 0.1
    if batch_valid:
        score += 10
    if exp_valid is False:
        score -= 20

   
    final_score = max(0, min(100, int(score)))

    if final_score >= 75:
        label = "Genuine"
    elif final_score >= 50:
        label = "Suspicious"
    else:
        label = "Fake"

    reasons = []
    if results["name_match_score"] < 60:
        reasons.append("Medicine name does not strongly match DB.")
    if results["salt_match_score"] < 60:
        reasons.append("Salt does not strongly match DB.")
    if results["mfg_match_score"] < 50:
        reasons.append("Manufacturer not clearly found.")
    if not batch_valid and fields["batch"]:
        reasons.append("Batch number found but pattern mismatch.")
    if fields["batch"] is None:
        reasons.append("No batch number detected.")
    if fields["exp"] is None:
        reasons.append("No expiry date detected.")
    if exp_valid is False:
        reasons.append("Expiry date indicates product expired.")

  
    return {
        "label": label,
        "score": final_score,
        "reasons": reasons,
        "fields": fields,
        "db_med": med,
        "checks": {
            "batch_valid": batch_valid,
            "exp_valid": exp_valid
        }
    }


def analyze_image(image_path):
    lines = run_ocr(image_path)
    fields = extract_fields(lines)
    result = verify_extracted(fields)
    return result
