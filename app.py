import os
from flask import Flask, render_template, jsonify, request, render_template_string
import requests
from bs4 import BeautifulSoup
from google import genai

app = Flask(__name__)

try:
    ai_client = genai.Client()
except Exception as e:
    print(f"Warning: Gemini Client initialization failed: {e}")
    ai_client = None

DONE_FILE = "done.txt"

def get_done_urls():
    if not os.path.exists(DONE_FILE):
        return set()
    with open(DONE_FILE, "r", encoding="utf-8") as f:
        return set(line.strip() for line in f if line.strip())

def add_to_done(url):
    done_urls = get_done_urls()
    if url not in done_urls:
        with open(DONE_FILE, "a", encoding="utf-8") as f:
            f.write(url + "\n")

def scrape_news():
    sources = {
        "NDTV": {
            "url": "https://www.ndtv.com",
            "selector": "a[href*='/news/'], a[href*='/india-news/']"
        },
        "Mathrubhumi": {
            "url": "https://www.mathrubhumi.com/",
            "selector": "a[href*='/news/']"
        },
        "Manorama Online": {
            "url": "https://www.manoramaonline.com/",
            "selector": "a[href*='.html']"
        },
        "BBC": {
            "url": "https://www.bbc.com/",
            "selector": "a[href*='/news/articles/']"
        },
        "CNN": {
            "url": "https://www.cnn.com/",
            "selector": "a[href*='/2026/']"
        },
        "The Guardian (UK)": {
            "url": "https://www.theguardian.com/uk/commentisfree",
            "selector": "a[data-link-name='article']"
        }
    }

    grouped_articles = {}
    done_urls = get_done_urls()
    item_id = 1
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

    for source_name, config in sources.items():
        try:
            response = requests.get(config["url"], headers=headers, timeout=5)
            soup = BeautifulSoup(response.text, "html.parser")
            links = soup.select(config["selector"])
            
            source_list = []
            count = 0
            
            for link in links:
                title = link.text.strip()
                link_url = link.get("href", "")
                
                if len(title) < 25 or not link_url or "#" in link_url:
                    continue
                
                if link_url.startswith("/"):
                    link_url = config["url"].rstrip("/") + link_url
                
                is_done = link_url in done_urls
                
                source_list.append({
                    "id": item_id,
                    "title": title,
                    "url": link_url,
                    "is_done": is_done
                })
                
                item_id += 1
                count += 1
                if count >= 20:
                    break
            
            if source_list:
                grouped_articles[source_name] = source_list
                    
        except Exception as e:
            print(f"Skipping source {source_name}: {e}")
            continue
            
    return grouped_articles

@app.route("/")
def index():
    grouped_articles = scrape_news()
    return render_template("index.html", grouped_articles=grouped_articles)

@app.route("/mark-done", methods=["POST"])
def mark_done():
    data = request.json
    url = data.get("url")
    if url:
        add_to_done(url)
        return jsonify({"status": "success"})
    return jsonify({"status": "error"}), 400

# UPDATE ROUTE: Includes both the clipboard copy engine and a direct same-window link to Gemini
@app.route("/text-only")
def text_only():
    target_url = request.args.get("url")
    if not target_url:
        return "Missing URL parameter", 400
        
    try:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        res = requests.get(target_url, headers=headers, timeout=7)
        soup = BeautifulSoup(res.text, "html.parser")
        
        page_title = soup.find("h1").text.strip() if soup.find("h1") else "Text View"
        paragraphs = [p.text.strip() for p in soup.find_all("p") if len(p.text.strip()) > 20]
        
        html_template = """
        <!DOCTYPE html>
        <html>
        <head>
            <title>{{ title }}</title>
            <style>
                body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Georgia, serif; line-height: 1.6; max-width: 700px; margin: 0 auto; padding: 80px 20px 40px 20px; color: #222; background-color: #fcfcfc; }
                
                /* Sticky Top Control Panel Navbar */
                .control-panel { position: fixed; top: 0; left: 0; right: 0; height: 60px; background-color: #ffffff; border-bottom: 1px solid #e5e7eb; display: flex; align-items: center; justify-content: space-between; padding: 0 30px; z-index: 100; box-shadow: 0 1px 2px rgba(0,0,0,0.05); }
                .btn-group { display: flex; gap: 10px; }
                
                .btn { border: none; padding: 8px 16px; border-radius: 4px; font-weight: 600; font-family: sans-serif; font-size: 14px; cursor: pointer; transition: background 0.2s; text-decoration: none; display: inline-block; }
                
                .copy-btn { background-color: #2563eb; color: white; }
                .copy-btn:hover { background-color: #1d4ed8; }
                .copy-btn.success { background-color: #10b981; }
                
                /* Gemini Brand Button styling */
                .gemini-btn { background-color: #1e1e24; color: #f5f5f7; border: 1px solid #3c3c43; }
                .gemini-btn:hover { background-color: #2d2d35; }
                
                .brand { font-family: sans-serif; color: #6b7280; font-size: 13px; font-weight: 500; }
                
                h1 { border-bottom: 1px solid #eee; padding-bottom: 10px; font-size: 28px; margin-top: 20px; }
                p { margin-bottom: 20px; font-size: 18px; text-align: justify; }
                .meta { color: #666; font-size: 13px; margin-bottom: 30px; }
            </style>
        </head>
        <body>

            <div class="control-panel">
                <div class="brand">Text Mode</div>
                <div class="btn-group">
                    <button id="copyButton" class="btn copy-btn" onclick="copyArticleToClipboard()">Copy Content</button>
                    <a href="https://gemini.google.com" class="btn gemini-btn">Go to Gemini</a>
                </div>
            </div>

            <div id="articleContainer">
                <h1>{{ title }}</h1>
                <div class="meta">Text-only reading mode for: {{ url }}</div>
                {% for para in paragraphs %}
                    <p>{{ para }}</p>
                {% endfor %}
            </div>

            <script>
                function copyArticleToClipboard() {
                    const button = document.getElementById('copyButton');
                    const container = document.getElementById('articleContainer');
                    const articleText = container.innerText;
                    
                    navigator.clipboard.writeText(articleText).then(() => {
                        button.innerText = '✓ Copied!';
                        button.classList.add('success');
                        
                        setTimeout(() => {
                            button.innerText = 'Copy Content';
                            button.classList.remove('success');
                        }, 2500);
                    }).catch(err => {
                        console.error('Could not copy article text contents: ', err);
                        alert('Clipboard access denied.');
                    });
                }
            </script>
            
        </body>
        </html>
        """
        return render_template_string(html_template, title=page_title, paragraphs=paragraphs, url=target_url)
    except Exception as e:
        return f"Could not generate text-only view: {str(e)}", 500

@app.route("/summarize", methods=["POST"])
def summarize():
    if not ai_client:
        return jsonify({"status": "error", "message": "Gemini Key missing"}), 500

    data = request.json
    url = data.get("url")
    
    try:
        res = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=5)
        soup = BeautifulSoup(res.text, "html.parser")
        paragraphs = [p.text.strip() for p in soup.find_all("p") if len(p.text.strip()) > 20]
        page_text = " ".join(paragraphs)[:4000]
        
        prompt = f"Provide a layman summary for the following text in a clear bulleted format:\n\n{page_text}"
        response = ai_client.models.generate_content(model='gemini-2.5-flash', contents=prompt)
        return jsonify({"status": "success", "summary": response.text})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

if __name__ == "__main__":
    app.run(debug=True, port=5000)
