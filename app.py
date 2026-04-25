from fastapi import FastAPI, File, UploadFile, Form
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import shutil, os, uuid, json
from verifier import analyze_image

app = FastAPI()


app.mount("/static", StaticFiles(directory="static"), name="static")

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

@app.post("/api/upload-image")
async def upload_image(file: UploadFile = File(...)):
    ext = os.path.splitext(file.filename)[1]
    filename = f"{uuid.uuid4().hex}{ext}"
    path = os.path.join(UPLOAD_DIR, filename)

    with open(path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    result = analyze_image(path)

    med = result.get("db_med", {})
    result["db_name"] = med.get("name")
    result["purpose"] = med.get("purpose")
    result["side_effects"] = med.get("side_effects")

    return JSONResponse(result)


@app.post("/api/check-text")
async def check_text(name: str = Form(...), salt: str = Form(...)):
    with open("medicines.json") as f:
        meds = json.load(f)

    from rapidfuzz import fuzz

    best = None
    best_score = -1

    for m in meds:
        score = (
            fuzz.partial_ratio(name.lower(), m["name"].lower()) +
            fuzz.partial_ratio(salt.lower(), m["salt"].lower())
        )
        if score > best_score:
            best = m
            best_score = score

    label = (
        "Genuine (by text match)" if best_score >= 140 else
        "Suspicious (by text match)" if best_score >= 100 else
        "Not found in DB"
    )

    return {"label": label, "db": best, "score": best_score}


@app.get("/", response_class=HTMLResponse)
async def root():
    return FileResponse("static/index.html")

if __name__ == "__main__":
    app.run(debug=True)