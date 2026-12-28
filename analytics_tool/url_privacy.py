"""Local candidate counts. No URL, key or value crosses the result boundary."""
from dataclasses import dataclass
import re
import unicodedata
from urllib.parse import unquote

from .url_migration import _url

SECRET = {"token", "accesstoken", "refreshtoken", "idtoken", "authtoken", "resettoken",
          "apikey", "secret", "clientsecret", "password", "passwd", "pwd", "authorization",
          "session", "sessionid", "auth", "signature", "jwt", "authcode", "otp"}
IDENTITY = {"id", "uid", "userid", "customerid", "clientid", "accountid", "subscriberid",
            "memberid", "phone", "mobile", "phonenumber", "username", "deviceid"}
EMAIL = {"email", "mail", "emailaddress", "usermail", "useremail"}
ADDRESS = re.compile(r"[\w.+-]{1,128}@[\w-]{1,64}(?:\.[\w-]{1,64})+")
UUID = re.compile(r"(?i)\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b")
CREDENTIAL = re.compile(r"(?i)(?:\bbearer\s+\S{6,}|\beyJ[\w-]{5,}\.[\w-]{5,}\.[\w-]{5,}|\b(?:sk-|ghp_)[\w-]{16,})")


@dataclass(frozen=True)
class Counts:
    total: int
    flagged: int
    secrets: int
    identifiers: int
    emails: int
    incomplete: int


def _inspect(raw):
    if not isinstance(raw, str) or len(raw) > 8192 or not raw.isprintable():
        return set(), True
    page, _, fragment = raw.partition("#")
    base, _, query = page.partition("?")
    # Validate only the base. Never pass query/fragment content to cached URL parsers.
    if "@" in base.partition("://")[2].partition("/")[0] or not _url(base):
        return set(), True
    flags = set()
    incomplete = False
    for text in (query, fragment):
        if not text:
            continue
        for depth in range(3):
            if re.search(r"%(?![0-9a-fA-F]{2})", text) or not text.isprintable():
                incomplete = True
            normalized = unicodedata.normalize("NFKC", text)
            if ADDRESS.search(normalized):
                flags.add("email")
            if UUID.search(normalized):
                flags.add("id")
            if CREDENTIAL.search(normalized.replace("+", " ")):
                flags.add("secret")
            # Inspect raw fields and nested route starts without splitting values
            # on slashes or treating path segments as independent parameters.
            for match in re.finditer(r"(?:^|[&;?#])([^&;?#=]+)=(?=[^&;])", normalized):
                key = re.sub(r"[-_. ]", "", match.group(1).casefold())
                if key in SECRET:
                    flags.add("secret")
                if key in IDENTITY:
                    flags.add("id")
                if key in EMAIL:
                    flags.add("email")
            if not re.search(r"%[0-9a-fA-F]{2}", text):
                break
            if depth == 2:
                incomplete = True
                break
            try:
                text = unquote(text, errors="strict")
            except UnicodeError:
                incomplete = True
                break
    return flags, incomplete


def count(urls):
    total = flagged = secrets = identifiers = emails = incomplete = 0
    for url in urls:
        flags, partial = _inspect(url)
        total += 1
        flagged += bool(flags)
        secrets += "secret" in flags
        identifiers += "id" in flags
        emails += "email" in flags
        incomplete += partial
    return Counts(total, flagged, secrets, identifiers, emails, incomplete)


def title(language):
    return "URL privacy" if language == "en" else "URL gizliliği"


def describe(c, sample, language):
    def t(tr, en):
        return en if language == "en" else tr

    return "\n".join([
        t("TEMSİLİ", "SAMPLE") if sample else t("Yüklenen trafik verisi", "Loaded traffic data"),
        t("Aday içeren URL / toplam", "URLs with candidates / total") + f"   {c.flagged} / {c.total}",
        t("Eksik incelenen URL", "Partially checked URLs") + f"   {c.incomplete}", "",
        t("Erişim bilgisi veya oturum", "Credential or session") + f"   {c.secrets}",
        t("Doğrulanırsa URL’den kaldırın ve açığa çıkan anahtarı yenileyin.",
          "If confirmed, remove it from URLs and rotate exposed credentials."), "",
        t("Olası kimlik", "Possible identifier") + f"   {c.identifiers}",
        t("Kişiye özel kimliklerin bağlantılara eklenmesini önleyin.",
          "Keep personal identifiers out of links."), "",
        t("E-posta", "Email") + f"   {c.emails}",
        t("Adresleri kampanya ve form bağlantılarından çıkarın.",
          "Remove addresses from campaign and form links."), "",
        t("Yalnız parametreler ve # bölümü. Her URL kategori başına bir kez sayılır. "
          "Bozuk veya uzun girdiler eksik incelenebilir. Adaylar kanıt değildir. "
          "Sıfır sonuç güvenlik garantisi vermez. Otomatik değişiklik yapılmaz.",
          "Parameters and fragments only. Each URL counts once per category. "
          "Malformed or long inputs may be incomplete. Candidates are not proof. "
          "Zero matches cannot guarantee safety. No automatic changes.")])
