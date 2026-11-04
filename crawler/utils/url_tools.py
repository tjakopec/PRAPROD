from urllib.parse import urlparse

def normalize_url(url):
    url = url.split('#')[0].strip().rstrip('/')
    parsed = urlparse(url)
    if parsed.path == "" or parsed.path == "/":
        url = f"{parsed.scheme}://{parsed.netloc}"
    return url

def is_internal_link(link_domain, base_domain, root_domain):
    link_domain = link_domain.lower().strip()
    base_domain = base_domain.lower().strip().replace("www.", "")
    root_domain = root_domain.lower().strip().replace("www.", "")
    
    link_clean = link_domain.replace("www.", "")
    
    return link_clean == root_domain or link_clean.endswith("." + root_domain) or \
           link_clean == base_domain or link_clean.endswith("." + base_domain)

def is_actual_subdomain(link_domain, base_domain, root_domain):
    """
    Strogo utvrđuje radi li se o stvarnoj poddomeni (npr. naklada.ffos.hr)
    ili se radi o korijenskom aliasu (npr. ffos.hr, www.ffos.hr) koji se NE SMIJE izdvojiti.
    """
    link_clean = link_domain.lower().strip().replace("www.", "")
    base_clean = base_domain.lower().strip().replace("www.", "")
    root_clean = root_domain.lower().strip().replace("www.", "")
    
    if link_clean == root_clean or link_clean == base_clean:
        return False
        
    if link_clean.endswith("." + root_clean) or link_clean.endswith("." + base_clean):
        return True
        
    return False