import re
from bs4 import BeautifulSoup

def clean_html_text(soup):
    clean_soup = BeautifulSoup(soup.encode(), "html.parser")
    for element in clean_soup(["script", "style", "meta", "noscript", "header", "footer"]):
        element.decompose()
    return re.sub(r'\s+', ' ', clean_soup.get_text()).strip()