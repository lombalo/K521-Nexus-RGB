"""Verify that Chromium decodes the actual webfont and applies it to content."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

site = Path(sys.argv[1]).resolve()
page = site / "fa/index.html"
test = site / "fa/.font-check.html"
script = r"""
<script>
(async () => {
  try {
    const sample = 'نورپردازی کیبورد فارسی وزیرمتن ۱۲۳۴۵۶۷۸۹۰';
    for (const weight of [400, 700, 900]) {
      const faces = await document.fonts.load(weight + ' 24px Vazirmatn', sample);
      if (!faces.length || !faces.every(f => f.family.replace(/["']/g, '') === 'Vazirmatn' && f.status === 'loaded')) {
        throw Error('Vazirmatn font not loaded at weight ' + weight);
      }
    }
    for (const selector of ['body', 'h1', 'h2', 'p', '.navlinks a', '.hero-actions a', 'footer p']) {
      const element = document.querySelector(selector);
      if (!element || !getComputedStyle(element).fontFamily.startsWith('Vazirmatn')) {
        throw Error('Wrong font on ' + selector);
      }
    }
    document.body.setAttribute('data-vazirmatn-test', 'pass');
  } catch (error) {
    document.body.setAttribute('data-vazirmatn-test', 'fail');
    document.body.setAttribute('data-vazirmatn-error', String(error));
  }
})();
</script>
"""
browser = next((p for n in ("google-chrome", "chromium", "chromium-browser") if (p := shutil.which(n))), None)
if not browser:
    raise SystemExit("A Chromium browser is required to verify Vazirmatn.")
text = page.read_text(encoding="utf-8")
if "data:font/woff2;base64," not in text:
    raise SystemExit("The published page did not embed the font.")
try:
    test.write_text(text.replace("</body>", script + "</body>", 1), encoding="utf-8")
    with tempfile.TemporaryDirectory() as profile:
        result = subprocess.run(
            [browser, "--headless", "--no-sandbox", "--disable-dev-shm-usage",
             "--disable-gpu", "--allow-file-access-from-files",
             "--disable-background-networking", "--no-first-run",
             "--user-data-dir=" + profile, "--virtual-time-budget=12000",
             "--dump-dom", test.as_uri()],
            capture_output=True, text=True, timeout=60,
        )
    if result.returncode or 'data-vazirmatn-test="pass"' not in result.stdout:
        import re
        error = re.search(r'data-vazirmatn-error="([^"]*)"', result.stdout)
        raise SystemExit("Chromium font verification failed: " + (error.group(1) if error else result.stderr[-1200:]))
    print("PASS: Chromium decoded Vazirmatn at weights 400/700/900 and applied it to Persian titles, body, buttons, navigation and footer.")
finally:
    test.unlink(missing_ok=True)
