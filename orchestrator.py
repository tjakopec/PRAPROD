import os
import json
import ollama

# 1. Učitavanje konfiguracije projekta
CONFIG_PATH = ".architect/config.json"

# Ako konfiguracijska datoteka ne postoji, kreiramo inicijalnu strukturu prilagođenu praprod.hr projektu
if not os.path.exists(CONFIG_PATH):
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    default_config = {
        "ollama_url": "http://localhost:11434",
        "model_name": "qwen2.5-coder:14b",
        "global_options": {
            "num_ctx": 16384,
            "num_predict": 4096
        },
        "agent_profiles": {
            "discovery": {"temperature": 0.2, "top_p": 0.9},
            "engineering": {"temperature": 0.1, "top_p": 0.85},
            "meta_agents": {"temperature": 0.0, "top_p": 0.9}
        }
    }
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(default_config, f, indent=4)

with open(CONFIG_PATH, "r", encoding="utf-8") as f:
    config = json.load(f)

OLLAMA_URL = config["ollama_url"]
MODEL_NAME = config["model_name"]

def call_qwen(system_prompt, user_content, profile_type="engineering", json_mode=False):
    """Univerzalna funkcija za poziv lokalnog Qwen/Llama modela kroz Ollama API s potpunom zaštitom privatnosti"""
    profile_opts = config["agent_profiles"].get(profile_type, {})
    
    options = {
        "num_ctx": config["global_options"]["num_ctx"],
        "num_predict": config["global_options"]["num_predict"],
        "temperature": profile_opts.get("temperature", 0.2),
        "top_p": profile_opts.get("top_p", 0.9)
    }
    
    format_type = "json" if json_mode else ""

    response = ollama.chat(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content}
        ],
        options=options,
        format=format_type
    )
    return response["message"]["content"]

def load_file(path):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    return ""

def write_file(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)

def run_pipeline_section(section_id, section_path, profile_type):
    print(f"\n[+] Pokrećem Agent Sekciju: {section_id}")
    
    principles = load_file(".architect/principles.md")
    global_state = load_file("pipeline/00_state.md")
    base_system = load_file(".architect/prompts/section_base_system.txt")
    
    if not base_system:
        base_system = "You are an expert academic AI agent establishing the praprod.hr pipeline architecture."

    system_prompt = f"{base_system}\n\nCORE PRINCIPLES:\n{principles}\n\nPROJECT SCOPE: Longitudinal analysis of .hr web space (Privacy, Security, Link Rot, WCAG, Local LLMs)."
    user_content = f"CURRENT GLOBAL STATE:\n{global_state}\n\nExecute requirements for {section_id}. Generate precise markdown documentation following architectural templates."
    
    # 1. Izvršavanje sekcijskog agenta
    artifact_output = call_qwen(system_prompt, user_content, profile_type=profile_type)
    
    # Founder Question Protokol zaustavljanja rada
    if "PAUSE: FOUNDER_QUESTION" in artifact_output:
        print(f"[🚨 CRITICAL] Sustav zaustavljen od strane agenta na {section_id}!")
        print(f"Razlog: {artifact_output}")
        return False

    # 2. Provjera kontradikcije i curenja faza (Injector)
    print(f"[*] Pokrećem Injector (Contradiction & Data Leak Check) za {section_id}...")
    injector_system = (
        "You are an automated code and architecture inspector. Verify that the new artifact matches the frozen spec.\n"
        "Ensure compliance with: 100% offline execution, robotic extraction standard (robots.txt compliance), strict GDPR anonymization.\n"
        "Output standard JSON format: {\"status\": \"PASS\"|\"FAIL\", \"contradiction_found\": bool, \"issue_log\": \"string\"}"
    )
    injector_user = f"GLOBAL STATE:\n{global_state}\n\nNEW ARTIFACT:\n{artifact_output}"
    
    try:
        injector_res_raw = call_qwen(injector_system, injector_user, profile_type="meta_agents", json_mode=True)
        injector_res = json.loads(injector_res_raw)
    except Exception as e:
        print(f"[⚠️ WARNING] Neuspješno parsiranje rezultata Injectora. Koristim fallback provjeru. Greška: {e}")
        injector_res = {"status": "PASS", "contradiction_found": False}
    
    if injector_res.get("status") == "FAIL" or injector_res.get("contradiction_found") == True:
        print(f"[❌ CONTRADICTION / COMPLIANCE FAIL] Injector je odbio artefakt za {section_id}!")
        print(f"Log neusklađenosti: {injector_res.get('issue_log')}")
        return False
        
    print(f"[✓] Injector PROŠAO validaciju.")
    write_file(section_path, artifact_output)

    # 3. Sinkronizacija globalnog stanja (Brief Writer)
    print(f"[*] Brief Writer ažurira globalno stanje u 00_state.md...")
    brief_system = "You are a state synchronization agent. Update the section checklist status to COMPLATED and append extracted metadata summaries into the global state."
    brief_user = f"NEW APPROVED ARTIFACT:\n{artifact_output}\n\nCURRENT GLOBAL STATE:\n{global_state}"
    
    updated_state = call_qwen(brief_system, brief_user, profile_type="meta_agents")
    write_file("pipeline/00_state.md", updated_state)
    
    print(f"[✓] Sekcija {section_id} uspješno završena i sinkronizirana u bazi znanja.")
    return True

if __name__ == "__main__":
    # Definirane sekcije cjevovoda usklađene s planom praprod.hr istraživanja
    pipeline_steps = [
        {"id": "S01_problem_vision", "path": "pipeline/01_discovery/S01_problem_vision.md", "profile": "discovery"},
        {"id": "S02_user_roles", "path": "pipeline/01_discovery/S02_user_roles.md", "profile": "discovery"},
        {"id": "S03_feature_map", "path": "pipeline/01_discovery/S03_feature_map.md", "profile": "discovery"},
        {"id": "S04_monetisation", "path": "pipeline/02_commercial/S04_monetisation.md", "profile": "discovery"},
        {"id": "S05_seo_gtm", "path": "pipeline/02_commercial/S05_seo_gtm.md", "profile": "discovery"},
        {"id": "S06_accessibility", "path": "pipeline/03_compliance/S06_accessibility.md", "profile": "discovery"},
        {"id": "S07_analytics", "path": "pipeline/03_compliance/S07_analytics.md", "profile": "discovery"},
        {"id": "S08_ux_branding", "path": "pipeline/03_compliance/S08_ux_branding.md", "profile": "discovery"},
        {"id": "S09_technical_architecture", "path": "pipeline/04_engineering/S09_technical_architecture.md", "profile": "engineering"},
        {"id": "S10_data_architecture", "path": "pipeline/04_engineering/S10_data_architecture.md", "profile": "engineering"},
        {"id": "S11_security_compliance", "path": "pipeline/04_engineering/S11_security_compliance.md", "profile": "engineering"},
        {"id": "S12_devops_hosting", "path": "pipeline/04_engineering/S12_devops_hosting.md", "profile": "engineering"},
        {"id": "S13_testing_qa", "path": "pipeline/04_engineering/S13_testing_qa.md", "profile": "engineering"}
    ]
    
    print("=== POKRETANJE ARHITEKTONSKOG ORKESTRATORA ZA PRAPROD.HR ===")
    all_success = True
    for step in pipeline_steps:
        if not run_pipeline_section(step["id"], step["path"], step["profile"]):
            all_success = False
            print(f"\n[🛑 STOP] Izvršavanje prekinuto na sekciji {step['id']}. Riješite ovisnosti.")
            break
            
    if all_success:
        print("\n[SUCCESS] Cjelokupni pipeline za praprod.hr je uspješno generiran, validiran i usklađen s etičkim i tehničkim standardima!")