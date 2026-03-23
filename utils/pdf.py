import os
from playwright.sync_api import sync_playwright

def generate_pdf_from_html(html_content, base_url=None):
    """Generates a PDF bytes object from an HTML string using Playwright."""
    with sync_playwright() as p:
        # Using chromium headless
        browser = p.chromium.launch(headless=True)
        context = browser.new_context()
        page = context.new_page()

        rendered_html = html_content
        if base_url and '<base ' not in rendered_html:
            normalized_base = str(base_url).rstrip('/') + '/'
            rendered_html = rendered_html.replace('<head>', f'<head><base href="{normalized_base}">', 1)
        
        # Set content to HTML string
        page.set_content(rendered_html, wait_until='networkidle')
        
        # Generate PDF bytes
        pdf_bytes = page.pdf(
            format="A4",
            print_background=True,
            margin={"top": "20mm", "bottom": "20mm", "left": "20mm", "right": "20mm"}
        )
        
        browser.close()
        return pdf_bytes
