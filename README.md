# MediStation WhatsApp Pharmacy Demo

React + Flask + MySQL demo. The chat simulator uses the real Flask API but does not send WhatsApp messages. Prescription extraction is SAMPLE DEMO DATA, not OCR and never a basis for dispensing.

## Requirements
Python 3.11+, Node.js 20+, MySQL 8+, VS Code and Postman.

## Backend - Windows PowerShell
```powershell
cd backend
py -3 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```
Edit `.env`, create the database (`CREATE DATABASE medistation_whatsapp;`), then run `schema.sql` in MySQL Workbench and:
```powershell
python app.py
```
API: http://localhost:5000

## Frontend - new terminal
```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```
Open http://localhost:5173.

## Demo flow
1. Chat Simulator: send a message with customer name and phone.
2. Upload JPG/PNG/PDF prescription.
3. Prescriptions: inspect the original file and sample extraction.
4. Pharmacist reviews the original, selects an actual inventory product and approves.
5. Create order; Orders tab shows it and supports status updates.
6. Inventory displays MySQL products.

## Real WhatsApp
Configure Meta Cloud API credentials in backend `.env`, expose Flask through HTTPS, configure callback `/webhook/whatsapp`, verify token and subscribe to `messages`. The webhook route is a starter stub: production must validate `X-Hub-Signature-256`, parse/deduplicate events, download media using Graph API and send replies. Do not put Meta tokens in React.

## Production blockers
Add authentication/RBAC, private S3 storage, real OCR/vision service, pharmacist audit trail, encryption, consent/retention controls, secure signed file access, payment gateway with server-side verification, idempotency, stock reservation and delivery integration. Confirm Indian pharmacy licensing/online dispensing requirements with the responsible licensed pharmacist and legal adviser. OCR never approves a prescription.
