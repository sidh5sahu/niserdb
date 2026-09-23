from __future__ import print_function

import requests
import re
import os
import json
import sys
import logging
import tempfile
import subprocess
import json
import warnings
from base64 import b64encode, b64decode
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
import urllib3
from urllib.parse import urlparse
from requests.utils import requote_uri

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
requests.packages.urllib3.disable_warnings()
# warnings.filterwarnings("error")

if sys.version_info < (3,):
    from cookielib import Cookie, MozillaCookieJar
else:
    from http.cookiejar import Cookie, MozillaCookieJar

# Default location of the credentials file used for automatic (non-interactive)
# login. Format (see load_credentials_from_file below):
#   line 1: username
#   line 2: password
DEFAULT_CRED_FILE = "credential_dca.txt"


def load_credentials_from_file(cred_file):
    """
    Read username/password from a local credentials file so that
    login_sign_on() never has to prompt interactively.

    Expected file format (credential_dca.txt):
        myusername
        mysecretpassword

    Blank lines are ignored. Raises if the file is missing or malformed.

    NOTE: storing a plaintext password on disk is inherently insecure.
    Make sure the file has restrictive permissions, e.g.:
        chmod 600 credential_dca.txt
    and that it is never committed to version control (.gitignore it).
    """
    if not os.path.isfile(cred_file):
        raise Exception(
            "Credential file not found: %s. Create it with two lines: "
            "username on the first line, password on the second." % cred_file
        )

    with open(cred_file, 'r') as f:
        lines = [line.strip() for line in f.readlines() if line.strip() != '']

    if len(lines) < 2:
        raise Exception(
            "Credential file %s must contain at least two non-empty lines: "
            "username then password." % cred_file
        )

    username = lines[0]
    password = lines[1]
    return username, password


def findformeotppage(html_content):
    soup = BeautifulSoup(html_content, 'html.parser')
    otp_form = soup.find('form', {'id': 'kc-otp-login-form'})
    if otp_form is None:
        # Try to surface *why* -- most commonly this is a bad
        # username/password, so CERN SSO redisplays the login form (or an
        # error page) instead of the OTP form.
        title = soup.find('title')
        title_text = title.get_text(strip=True) if title else '<no title>'
        err = soup.find(id='input-error') or soup.find(class_='alert-error') or soup.find(class_='kc-feedback-text')
        err_text = err.get_text(strip=True) if err else None
        raise Exception(
            "Expected the OTP form (id='kc-otp-login-form') but it wasn't on "
            "the page. Page title: %r. Error message on page: %r. This "
            "usually means the username/password in your credentials file "
            "were rejected, or the account isn't set up for 2FA. Full page "
            "was dumped to /tmp/r2_debug.html -- open it in a browser or "
            "text editor to see exactly what CERN SSO returned."
            % (title_text, err_text)
        )
    action_url = otp_form['action']
    method = otp_form['method']
    # NOTE: the OTP/2FA code is time-based and changes on every login, so it
    # cannot be read from a static credentials file the same way the
    # username/password can. This still needs to come from the user's
    # authenticator app at the moment of login. If you want this automated
    # too, that requires TOTP generation from your 2FA secret (e.g. with
    # `pyotp`) -- let me know and I can wire that in separately, since it
    # involves handling an additional secret.
    otp = input("Otp: ")

    otp_input = otp_form.find('input', {'id': 'otp'})
    otp_input['value'] = otp
    form_data = {}
    for input_tag in otp_form.find_all('input'):
        form_data[input_tag.get('name')] = input_tag.get('value', '')
    return action_url, form_data


def login_page1(html_content, username, password):
    soup = BeautifulSoup(html_content, 'html.parser')
    login_form = soup.find('form', {'id': 'kc-form-login'})
    action_url = login_form['action']
    form_data = {}
    for input_tag in soup.find_all('input'):
        name = input_tag.get('name')
        value = input_tag.get('value', '')
        form_data[name] = value

    form_data['username'] = username
    form_data['password'] = password

    return action_url, form_data


class CernSSO:
    DEFAULT_TIMEOUT_SECONDS = 10

    def load_cookies_from_mozilla(self, filename):
        ns_cookiejar = MozillaCookieJar()
        ns_cookiejar.load(filename, ignore_discard=True, ignore_expires=True)
        return ns_cookiejar

    def krb_sign_on(self, url, cookiejar={}, force_level=0):
        tfile = tempfile.mktemp()
        cmd = 'auth-get-sso-cookie -u "%s" -o "%s" -v --nocertverify' % (url, tfile)
        with warnings.catch_warnings():
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell=True)
        logging.debug("%s returned %s" % (cmd, p.returncode))
        logging.debug(p.stdout.read())
        err = p.stderr.read()
        logging.debug(err)
        cookies = self.load_cookies_from_mozilla(tfile)
        os.remove(tfile)
        return cookies

    def file_mtime(self, file_path):
        try:
            return os.path.getmtime(file_path)
        except OSError:
            return -1

    def html_root(self, r):
        """
        Kept for backward compatibility, but no longer used internally.
        Parsing arbitrary HTML with a strict XML parser is fragile (real
        HTML pages routinely contain constructs that aren't well-formed
        XML, e.g. unescaped '&' in URLs, stray entities, etc.), which is
        what caused:
            xml.etree.ElementTree.ParseError: not well-formed (invalid token)
        Use BeautifulSoup (see read_form / login_sign_on) instead.
        """
        c = r.content.decode('utf-8')
        c = re.sub('<meta [^>]*>', '', c, flags=re.IGNORECASE)
        c = re.sub('<hr>', '', c, flags=re.IGNORECASE)
        c = re.sub("=\\'([^']*)\\'", r'="\g<1>"', c, flags=re.IGNORECASE)
        c = re.sub(" autofocus ", " ", c, flags=re.IGNORECASE)
        c = re.sub('<img ([^>]*)>', r'<img \g<1>/>', c, flags=re.IGNORECASE)
        c = re.sub('<script>[^<]*</script>', '', c, flags=re.IGNORECASE)
        return ET.fromstring(c)

    def read_form(self, r):
        """
        Extract the first <form> on the page (action + all input
        name/value pairs) using BeautifulSoup instead of ElementTree.
        BeautifulSoup's html.parser tolerates real-world, not-strictly-
        well-formed HTML, which ElementTree does not.
        """
        soup = BeautifulSoup(r.content, 'html.parser')
        form = soup.find('form')
        if form is None:
            raise Exception(
                "No <form> found in response while parsing SSO page "
                "(login may have failed, or the page layout changed). "
                "URL: %s" % getattr(r, 'url', '<unknown>')
            )
        action = form.get('action')
        form_data = {}
        for input_tag in form.find_all('input'):
            name = input_tag.get('name')
            if name is not None:
                form_data[name] = input_tag.get('value', '')
        return action, form_data

    def is_email(self, s):
        regex = r'^[a-z0-9]+[\._]?[a-z0-9]+[@]\w+[.]\w{2,3}$'
        return re.search(regex, s)

    def split_url(self, url):
        a = len(urlparse(url).query) + len(urlparse(url).path)
        return url[:-(a + 1)], url[len(url) - a - 1:]

    def login_sign_on(self, url, login_type, cache_file=".session.cache", force_level=0,
                       cred_file=DEFAULT_CRED_FILE):
        """
        cred_file: path to a local file containing "username\\npassword" on
        the first two non-empty lines. When credentials are needed (no valid
        cache yet, or force_level requests a fresh login) they are read from
        this file instead of prompting via input()/getpass().
        """

        from ilock import ILock
        from os import remove, path

        cache = None
        cache_file = path.abspath(cache_file)
        cache_lock_id = b64encode(cache_file.encode('utf-8')).decode()
        cache_time = self.file_mtime(cache_file)

        with ILock(cache_lock_id):

            if force_level == 1 and cache_time != self.file_mtime(cache_file):
                force_level = 0

            if force_level == 2:
                remove(cache_file)

            if path.isfile(cache_file):

                logging.debug('%s found', cache_file)
                with open(cache_file, 'r') as f:
                    cache = json.loads(f.read())

            else:

                logging.debug('%s not found', cache_file)

            if force_level > 0 or cache is None or 'cookies' not in cache:

                if cache is not None and 'secret' in cache:
                    secret = b64decode(cache['secret'].encode()).decode()
                    username, password = secret.split('/')
                    password = b64decode(password.encode()).decode()
                else:
                    # Non-interactive: read credentials from file instead of
                    # prompting with input()/getpass().
                    username, password = load_credentials_from_file(cred_file)
                    logging.warning('Credentials will be stored in a NOT secure way!')

                with requests.Session() as s:

                    r1 = s.get(url, timeout=10, verify=False, allow_redirects=True)
                    r1.raise_for_status()

                    if self.is_email(username):
                        logging.debug("%s is guest account." % username)

                        soup = BeautifulSoup(r1.content, 'html.parser')
                        link = soup.find('a', {'id': 'zocial-guest'})
                        if link is None:
                            raise Exception(
                                "Could not find guest login link ('#zocial-guest') "
                                "on SSO page. URL: %s" % r1.url
                            )
                        guest_url = self.split_url(r1.url)[0] + self.split_url(link.get('href'))[1]
                        logging.debug(guest_url)
                        r1 = s.get(guest_url, timeout=10, verify=False, allow_redirects=True)
                        r1.raise_for_status()

                    else:
                        logging.debug("%s is a regular account." % username)

                    action, form_data = login_page1(r1.content.decode('utf-8'), username, password)
                    # action, form_data = self.read_form(r1)

                    # form_data['username'] = username
                    # form_data['password'] = password

                    r2 = s.post(url=action, data=form_data, timeout=self.DEFAULT_TIMEOUT_SECONDS,
                                allow_redirects=True, verify=False)
                    r2.raise_for_status()
                    if login_type == 'simple':
                        action, form_data = self.read_form(r2)
                        r3 = s.post(url=action, data=form_data, timeout=self.DEFAULT_TIMEOUT_SECONDS,
                                    allow_redirects=True, verify=False)
                    elif login_type == '2fa':
                        # DEBUG: dump the page we got back after submitting
                        # username/password so we can see what CERN SSO
                        # actually returned (error page? OTP page? something
                        # else?) instead of guessing. Remove once diagnosed.
                        with open('/tmp/r2_debug.html', 'wb') as dbgf:
                            dbgf.write(r2.content)
                        logging.warning('Dumped post-login response to /tmp/r2_debug.html for inspection')

                        # OTP still comes from input() inside findformeotppage()
                        # -- see the note there for why this one can't be
                        # sourced from the static credentials file.
                        action, form_data = findformeotppage(r2.content.decode('utf-8'))
                        r3 = s.post(url=action, data=form_data, timeout=self.DEFAULT_TIMEOUT_SECONDS,
                                    allow_redirects=True, verify=False)
                        action, form_data = self.read_form(r3)
                        r4 = s.post(url=action, data=form_data, timeout=self.DEFAULT_TIMEOUT_SECONDS,
                                    allow_redirects=True, verify=False)

                    cache = {
                        'secret': b64encode((username + '/' + b64encode(password.encode()).decode()).encode()).decode(),
                        'location': url,
                        'cookies': {c.name: c.value for c in s.cookies}
                    }

                    with open(cache_file, 'w') as f:
                        f.write(json.dumps(cache))

            return cache['cookies']


class RhApiRowCountError(Exception):

    def __init__(self, totalRows, fetchedRows):
        self.totalRows = totalRows
        self.fetchedRows = fetchedRows

    def __str__(self):
        return 'Total rows count (%d) mismatch with fetched rows count (%d)' % (self.totalRows, self.fetchedRows)


class RhApiRowLimitError(Exception):

    def __init__(self, count, rowsLimit):
        self.count = count
        self.rowsLimit = rowsLimit

    def __str__(self):
        return 'Rows count (%d) is larger than rows limit (%d) for a single result' % (self.count, self.rowsLimit)


class RhApiPageSizeError(Exception):

    def __init__(self, count, rowsLimit, pageSize):
        self.count = count
        self.rowsLimit = rowsLimit
        self.pageSize = pageSize

    def __str__(self):
        return 'Page size (%d) is larger than rows limit (%d) for a single result' % (self.pageSize, self.rowsLimit)


class BadColumnNameError(Exception):

    def __init__(self, bad_column, columns_list, table_name):
        self.bad_column = bad_column
        self.columns_list = columns_list
        self.table_name = table_name

    def __str__(self):
        return 'Column name (%s) does not exist in the table (%s). Try these columns: (%s).' \
               % (self.bad_column, self.table_name, json.dumps(self.columns_list))


class RhApi:
    """
    RestHub API object
    """

    def __init__(self, url, debug=False, sso=None, cred_file=DEFAULT_CRED_FILE):
        """
        Construct API object.
        url: URL to RestHub endpoint, i.e. http://localhost:8080/api
        debug: should debug messages be printed out? Verbose!
        sso: use cookie provider from SSO_COOKIE_PROVIDER string
        cred_file: path to a file with "username\\npassword" used for
                   automatic (non-interactive) login when sso='login' or
                   sso='login2'. Defaults to "credential_dca.txt" in the
                   current directory.
        """
        if re.match("/$", url) is None:
            url = url + "/"
        self.url = url
        self.debug = debug
        self.cred_file = cred_file
        self.dprint("url = ", self.url)

        self.cprov = None
        if sso is not None and re.search("^https", url):
            if sso == 'login':
                self.cprov = lambda url, force_level: (
                    CernSSO().login_sign_on(url, force_level=force_level, login_type='simple',
                                             cred_file=self.cred_file), force_level)
            if sso == 'login2':
                self.cprov = lambda url, force_level: (
                    CernSSO().login_sign_on(url, force_level=force_level, login_type='2fa',
                                             cred_file=self.cred_file), force_level)
            if sso == 'krb':
                self.cprov = lambda url, force_level: (CernSSO().krb_sign_on(url), 2)

    def _action(self, action, url, headers, data):
        force_level = 0
        while True:

            cookies = None
            if self.cprov is not None:
                cookies, force_level = self.cprov(self.url, force_level)

            with warnings.catch_warnings():
                r = action(url=url, headers=headers, data=data, cookies=cookies, verify=False)

            if r.status_code == 200 and r.url.startswith(SSO_LOGIN_URL):
                if force_level < 2:
                    force_level = force_level + 1
                    continue
                else:
                    if self.cprov is None:
                        raise Exception('Resource is secured by SSO. Please try --sso')
                    else:
                        raise Exception('Error while logging to HTTPS/SSO')

            return r

    def dprint(self, *args):
        """
        Print debug information
        """
        if self.debug:
            print("RhApi:", end='')
            for arg in args:
                print(arg, end='')
            print()

    def get(self, parts, data=None, headers=None, params=None, verbose=False, cols=False, inline_clobs=False,
            method=None):
        """
        General API call (do not use it directly!)
        """

        if type(params) != dict: params = {}
        if verbose: params["_verbose"] = True
        if cols: params["_cols"] = True
        if inline_clobs: params["_inclob"] = True

        callurl = self.url + "/".join(requote_uri(str(p)) for p in parts)
        callurl = callurl + "?" + "&".join(p + "=" + requote_uri(str(params[p])) for p in params.keys())

        sdata = None
        if data != None:
            sdata = json.dumps(data)

        self.dprint(callurl, "with payload", sdata, "and headers", headers)

        if method is None:
            if data is None:
                method = 'get'
            else:
                method = 'post'
        else:
            method = method.lower()

        action = getattr(requests, method, None)
        if action:
            resp = self._action(action, headers=headers, url=callurl, data=data)
        else:
            raise NameError('Unknown HTTP method: ' + method)

        self.dprint("Response", resp.status_code, " ".join(str(resp.headers.get('content-type')).split("\r\n")))

        if resp.status_code == requests.codes.ok:
            rdata = resp.text
            if re.search("json", resp.headers.get('content-type')):
                try:
                    return json.loads(rdata)
                except TypeError as e:
                    self.dprint(e)
                    return rdata
            else:
                return rdata
        elif resp.status_code < 300:
            return None
        else:
            raise Exception('Response (' + str(resp.status_code) + '): ' + resp.text)

    def lob(self, url, file_name=None):
        """
        Retrieve blob from url.
        """
        action = getattr(requests, "get", None)
        resp = self._action(action, url=url, headers=None, data=None)

        self.dprint("Response", resp.status_code, " ".join(str(resp.headers.get('content-type')).split("\r\n")))

        if resp.status_code == requests.codes.ok:
            if file_name is not None:
                with open(file_name, "wb") as f:
                    f.write(resp.content)
                return True
            else:
                return resp.content
        elif resp.status_code < 300:
            return None
        else:
            raise Exception('Response (' + str(resp.status_code) + '): ' + resp.text)

    def info(self, verbose=False):
        return self.get(["info"], verbose=verbose)

    def folders(self, verbose=False):
        return list(self.get(["tables"], verbose=verbose).keys())

    def tables(self, folder, verbose=False):
        raw = self.get(["tables"], verbose=verbose)
        d = []
        for t in raw[folder].keys():
            d.append(t)
        return d

    def table(self, folder, table, verbose=False):
        return self.get(["table", folder, table], verbose=verbose)

    def qid(self, query):
        return self.get(["query"], query)

    def query(self, qid, verbose=False):
        return self.get(["query", qid], verbose=verbose)

    def clean(self, qid, verbose=False):
        return self.get(["query", qid, "cache"], verbose=verbose, method='DELETE')

    def count(self, qid, params=None, verbose=False):
        return int(self.get(["query", qid, "count"], params=params, verbose=verbose))

    def histo(self, qid, column, bins=None, bounds=None, params=None, verbose=False):
        path = ["query", qid, "histo", column]

        assert bounds is None or (isinstance(bounds, (list, tuple)) and len(bounds) == 2 and all(
            isinstance(b, (int, float)) for b in bounds) and bounds[0] < bounds[1])
        if bounds: path += [",".join([str(i) for i in bounds])]

        assert bins is None or isinstance(bins, (int))
        if bins: path += [bins]

        return self.get(path, params=params, verbose=verbose)

    def data(self, qid, params=None, form='text/csv', pagesize=None, page=None, verbose=False, cols=False,
             inline_clobs=False):
        rowsLimit = self.query(qid, verbose=True)["rowsLimit"]
        count = int(self.count(qid))

        ps = ["query", qid]
        if pagesize is None or page is None:
            if count > rowsLimit:
                raise RhApiRowLimitError(count, rowsLimit)
        else:
            if pagesize > rowsLimit:
                raise RhApiPageSizeError(count, rowsLimit, pagesize)
            else:
                ps.extend(["page", pagesize, page]);

        ps.append("data")
        return self.get(ps, None, {"Accept": form}, params, verbose=verbose, cols=cols, inline_clobs=inline_clobs)

    def csv(self, query, params=None, pagesize=None, page=None, verbose=False, inline_clobs=False):
        qid = self.qid(query)
        return self.data(qid, params, 'text/csv', pagesize, page, verbose=verbose, inline_clobs=inline_clobs)

    def xml(self, query, params=None, pagesize=None, page=None, verbose=False, inline_clobs=False):
        qid = self.qid(query)
        return self.data(qid, params, 'text/xml', pagesize, page, verbose=verbose, inline_clobs=inline_clobs)

    def json(self, query, params=None, pagesize=None, page=None, verbose=False, cols=False, inline_clobs=False):
        qid = self.qid(query)
        return self.data(qid, params, 'application/json', pagesize, page, verbose=verbose, cols=cols,
                         inline_clobs=inline_clobs)

    def json_all(self, query, params=None, verbose=False, cols=False, inline_clobs=False):
        rows = []

        qid = self.qid(query)
        rowsLimit = self.query(qid, verbose=True)["rowsLimit"]
        count = int(self.count(qid, params))
        pages = int(count / rowsLimit) + 1

        for page in range(1, (pages + 1)):
            data = self.data(qid, params, form="application/json", page=page, pagesize=rowsLimit, verbose=verbose,
                             cols=cols, inline_clobs=inline_clobs)
            rows.extend(data["data"])

        if count != len(rows):
            raise RhApiRowCountError(count, len(rows))

        return rows

    def json2(self, query, params=None, pagesize=None, page=None, verbose=False, cols=False, inline_clobs=False):
        qid = self.qid(query)
        return self.data(qid, params, 'application/json2', pagesize, page, verbose=verbose, cols=cols,
                         inline_clobs=inline_clobs)


SSO_LOGIN_URL = "https://auth.cern.ch/"

# ---------------------------------------------------------------------------
# Example usage:
#
#   RHAPI_URL = "https://cmsweb.cern.ch/dbs/prod/global/DBSReader/"
#   sso = 'login2'
#   rh = RhApi(RHAPI_URL, debug=False, sso=sso, cred_file="credential_dca.txt")
#
# credential_dca.txt (same directory, chmod 600):
#   myusername
#   mysecretpassword
#
# No username/password prompt will appear. The 2FA OTP prompt still appears
# on each login since the OTP is a one-time, time-based code that can't be
# read from a static file.
# ---------------------------------------------------------------------------
