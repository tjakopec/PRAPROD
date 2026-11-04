from email.utils import parsedate_to_datetime

def parse_http_date(headers_dict):
    last_mod = headers_dict.get("Last-Modified") or headers_dict.get("last-modified")
    if last_mod:
        try:
            return parsedate_to_datetime(last_mod)
        except Exception:
            return None
    return None