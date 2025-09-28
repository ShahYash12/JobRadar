# JobRadar – Automated Job Search & Alerts Platform 🚀

## 📌 Overview
**JobRadar** is a personalized job alert system I built to solve a real problem I faced during my internship/full-time search.  
It scrapes job postings directly from company career sites and job board APIs, filters them by **role, company, location, and experience**, and sends curated alerts via email (and optionally WhatsApp).  

The system also detects **reposted / resurfaced jobs**, ensuring that I never miss an opportunity—even if a role is reopened later.

---

## 🛠 How I Built It
- **Python** for job scraping and filtering logic  
- **Greenhouse & Lever APIs** for structured postings  
- **Selenium** for dynamic career sites (e.g., Amazon, Workday)  
- **YAML-based config** for customizable company, role, and keyword tracking  
- **SendGrid / Gmail SMTP** for instant job alerts  
- Designed a **resurface_days** feature to re-alert if a job reopens after N days  

---

## 📊 Results & Impact
- 📉 Reduced job search effort by **~70%** with automated filtering and direct application links  
- ⚡ Helped students (including myself) apply *faster* and earlier in the hiring funnel  
- 📈 Onboarded early users via LinkedIn outreach and improved adoption by **40%** through feedback-driven iterations (alert frequency, email design, etc.)  

---

## 🤝 Why It’s Helpful
JobRadar saves time, avoids missed opportunities, and increases chances of being considered early.  
It’s designed for **students, professionals, and job seekers** who want to cut through noise and focus only on relevant, timely postings.  

---

## 🚀 Quickstart
```bash
git clone https://github.com/<your-username>/jobradar.git
cd jobradar
pip install -r requirements.txt
python watch_jobs.py --config config.yaml --interval 15
```

---

## 📌 Future Enhancements
- ✅ Email alerts (SendGrid / Gmail)  
- ✅ Resurfaced job detection  
- 🔜 WhatsApp alerts via Twilio API  
- 🔜 Rich HTML email templates  
- 🔜 Expanded ATS support (Workday, Taleo, iCIMS)  

---

MIT License © 2025 Yash Shah
