# AgriSmart AI

An AI-assisted farming advisor for smallholder farmers. It checks soybean seed quality from a photo, recommends crops for a field, plans fertilizer within a budget, and answers farming questions, in English, Hindi and Marathi.

Project demo: https://drive.google.com/file/d/1xBT2KZPwgudBqCvWbBTdpPyJn5dPVM1w/view?usp=drivesdk

## Features

| Feature | How it works |
|---|---|
| **Seed quality detection** | Upload soybean photos. An EfficientNet-B0 model (PyTorch) sorts each seed into 5 classes (intact, broken, immature, skin-damaged, spotted), gives a quality grade, and can show a Grad-CAM heatmap of what the model looked at. Single and batch upload. |
| **Crop recommendation** | A gradient-boosting model ranks 40 crops from soil N, P, K, pH, temperature and rainfall, then adjusts the ranking for crop rotation (previous crop) and season. |
| **Fertilizer budget planner** | Works out the N, P and K shortfall for a crop and picks a fertilizer mix (Urea, DAP, MOP and others) that fits the farmer's budget and field size. Rule-based. |
| **Farming chatbot** | Google Gemini with an agriculture-focused system prompt. |
| **Weather** | Current conditions and forecast from OpenWeatherMap, with farming tips. |
| **Government schemes** | List of central and state schemes with links to apply. |
| **Marketplace** (basic) | Farmers list produce, buyers place orders, and sellers update order status. |
| **Multi-language** | English, Hindi and Marathi. |

## Architecture

```
React (Vite) frontend
   ├── Node/Express API ── Supabase (Postgres)      users, products, orders, schemes
   │       └── Clerk (auth), Gemini (chatbot)
   └── Flask ML service                             seed model, crop model, fertilizer planner
```

| Part | Stack |
|---|---|
| Frontend | React 18, Vite, React Router, Recharts, Framer Motion, Clerk |
| Backend | Node.js, Express, Supabase, Clerk token verification |
| ML service | Python, Flask, PyTorch/torchvision, scikit-learn, OpenCV |

## Model results

| Model | Result | Notes |
|---|---|---|
| Seed quality (EfficientNet-B0) | **93.6% test accuracy**, macro F1 0.936, on 784 held-out images | See the section below. |
| Crop recommendation (Gradient Boosting) | Not measured | The training and test CSVs are not in this repo yet. |
| Fertilizer planner | Rule-based | The included `data_core.csv` could not be learned (a fresh Random Forest gets ~15% with 5-fold cross-validation, same as guessing), so the app uses agronomic rules instead of a trained model. |

### How the seed model was evaluated

- **Data:** 5,513 images in 5 classes. 290 byte-identical duplicates (mostly in *Intact*) were removed first, leaving 5,223 unique images.
- **Split:** stratified 70/15/15 with a fixed seed: 3,656 train / 783 validation / 784 test. The file lists are saved in `ml-service/training/splits/`, so the test set never changes.
- **Training:** ImageNet-pretrained EfficientNet-B0; the last feature blocks and the classifier were fine-tuned with flips, rotation and colour jitter. The best epoch was chosen on the validation set only. Reproduce with `python training/train_soyabeen.py` from `ml-service/`.
- **Test set:** used once, at the end. Full metrics are in `ml-service/models/seed_model_metrics.json`.

| Class | Precision | Recall | F1 |
|---|---|---|---|
| Broken | 0.977 | 0.860 | 0.915 |
| Immature | 0.987 | 0.905 | 0.944 |
| Intact | 0.861 | 0.993 | 0.922 |
| Skin-damaged | 0.915 | 0.959 | 0.936 |
| Spotted | 0.951 | 0.969 | 0.960 |
| **Overall accuracy** | | | **0.936** |

The most common mistakes are broken seeds predicted as skin-damaged (15 of 150) and immature seeds predicted as intact (14 of 169), both visually close pairs. All images come from one dataset with a uniform background, so accuracy on field photos taken with a phone is likely to be lower.

### What the seed model looks at (Grad-CAM)

Each pair shows a test-set seed and its Grad-CAM heatmap; red marks the regions that drove the prediction. Rows, top to bottom: broken, immature, intact, skin-damaged, spotted.

<img src="docs/gradcam_examples.jpg" alt="Grad-CAM heatmaps on soybean seeds" width="600">

For damaged seeds the model focuses on the defect itself: the broken edge, the crack, the torn coat, the dark spot. For intact seeds the heat is spread out, as expected when there is no defect to point at.

## Running it locally

You need Node.js 18+, Python 3.10+, and accounts for Supabase, Clerk, Gemini and OpenWeatherMap.

**1. Backend** (port 5000)
```bash
cd backend
cp .env.example .env      # fill in your keys
npm install
npm run dev
```

**2. ML service** (port 5001)
```bash
cd ml-service
python -m venv venv
venv\Scripts\activate     # Windows   (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
python app.py
```

**3. Frontend** (port 5173)
```bash
cd frontend
cp .env.example .env      # fill in your keys
npm install
npm run dev
```

The Supabase project needs these tables: `users`, `products`, `orders`, `cart_items`, `schemes`, `user_applied_schemes`, `store_items`.

## Project structure

```
backend/      Express API (routes/, middleware/auth.js, config/supabase.js)
frontend/     React app (pages/, components/, contexts/, locales/)
ml-service/   Flask API (app.py, routes/, models/, training/)
dataset/      Soybean seed images, one folder per class
```

## Future work

- Test the seed model on real phone photos from the field.
- Add the crop model's training data and retrain it with real humidity values instead of a value derived from rainfall.
- Find a fertilizer dataset with learnable labels and replace the rule-based planner with a trained model.
- Deploy (frontend on Vercel; API and ML service on Render or Hugging Face Spaces).
- Add tests and finish marketplace checkout and stock tracking.

## Team

| Member | Worked on |
|---|---|
| _Name_ | _e.g. ML models and ML service_ |
| _Name_ | _e.g. Backend API and auth_ |
| _Name_ | _e.g. Frontend and multi-language support_ |
