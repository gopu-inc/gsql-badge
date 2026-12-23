#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Zarch Package Registry v5.2 - Production Edition
Sécurité renforcée, API versionnée, Cookies sécurisés
Stockage GitHub préservé
"""

import re
import os
import json
import base64
import secrets
import bcrypt
import tempfile
import shutil
import uuid
import requests
import tarfile
import hashlib
import hmac
import io
import logging
import logging.handlers
import tomllib
from datetime import datetime, timedelta
from functools import wraps
from pathlib import PurePosixPath
from urllib.parse import urlparse, urlencode, quote
from utils.profile_image import MAX_PROFILE_IMAGE_BYTES, normalize_profile_image
from utils.contact_mail import ContactDeliveryError, send_contact_email

# Flask et extensions
from flask import Flask, request, jsonify, g, render_template, make_response, session, redirect, flash, abort, Response
from flask_cors import CORS

# Sécurité avancée
import ssl
import cryptography
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from itsdangerous import URLSafeTimedSerializer  # Uniquement celui-ci
import jwt  # Pour les JWT
import bleach
import markupsafe
from markupsafe import escape
import pydantic
from pydantic import BaseModel, validator, ValidationError
import paramiko
import OpenSSL

# Logging structuré
from pythonjsonlogger import jsonlogger

# Variables d'environnement
from dotenv import load_dotenv

from datetime import datetime, timedelta
# Markdown
import markdown
from markdown.extensions import extra, codehilite, toc, tables


# ============================================================================
# CHARGEMENT DES VARIABLES D'ENVIRONNEMENT
# ============================================================================

load_dotenv()

# ============================================================================
# CONFIGURATION DE SÉCURITÉ
# ============================================================================

class SecurityConfig:
    # Clés de chiffrement
# Générez ces clés avec le script ci-dessous et utilisez-les DANS VOTRE ENVIRONNEMENT RENDER
    FERNET_KEY = "H7p9DlfJPZK7chq4irNFcY3W_fPLv4loxZ3DxAmlxYc="
    JWT_SECRET = "e8f2e4b8c6d4a1f9b7e3c5a7d9b1f3e5c7a9b1d3f5e7c9a1b3d5f7e9c1b3d5f7"
    APP_SECRET = "f7e8d9c0b1a2f3e4d5c6b7a8f9e0d1c2b3a4f5e6d7c8b9a0f1e2d3c4b5a6f7e8d9"
    COOKIE_SECRET = "a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6q7r8s9t0u1v2w3x4y5z6a7b8c9d0e1f2"
    # GitHub (inchangé)
    GITHUB_TOKEN = os.environ.get('GITHUB_TOKEN', "")
    GITHUB_REPO = os.environ.get('GITHUB_REPO', "gopu-inc/gsql-badge")
    GITHUB_USERNAME = os.environ.get('GITHUB_USERNAME', "gopu-inc")
    GITHUB_BRANCH = os.environ.get('GITHUB_BRANCH', "package-data")
    
    # Paramètres de sécurité
    SESSION_TIMEOUT = int(os.environ.get('SESSION_TIMEOUT', 960020))  # 1 heure
    TOKEN_EXPIRY = int(os.environ.get('TOKEN_EXPIRY', 904800))  # 7 jours
    MAX_CONTENT_LENGTH = int(os.environ.get('MAX_CONTENT_LENGTH', 100 * 1024 * 1024))  # 100MB
    RATE_LIMIT = int(os.environ.get('RATE_LIMIT', 210087))  # Requêtes par minute
    COOKIE_SECURE = os.environ.get('COOKIE_SECURE', 'False').lower() == 'true'
    COOKIE_SAMESITE = os.environ.get('COOKIE_SAMESITE', 'Lax')

DISCORD_CLIENT_ID = os.environ.get('DISCORD_CLIENT_ID', '1467542922139537469')
DISCORD_CLIENT_SECRET = os.environ.get('DISCORD_CLIENT_SECRET')
DISCORD_REDIRECT_URI = os.environ.get('DISCORD_REDIRECT_URI', 'https://gsql-badge.onrender.com/auth/discord/callback')
DISCORD_API_ENDPOINT = os.environ.get('DISCORD_API_ENDPOINT', 'https://discord.com/api/v10')
DISCORD_SCOPE = 'identify email guilds'
CONTACT_EMAIL = os.environ.get('CONTACT_EMAIL', 'info@iddet.space').strip() or 'info@iddet.space'
MCP_API_TOKEN = os.environ.get('MCP_API_TOKEN', '')
MCP_ALLOWED_ORIGINS = {
    origin.strip().rstrip('/')
    for origin in os.environ.get('MCP_ALLOWED_ORIGINS', '').split(',')
    if origin.strip()
}
MCP_PROTOCOL_VERSIONS = {
    '2025-11-25',
    '2025-06-18',
    '2025-03-26',
    '2024-11-05',
}
MCP_LATEST_PROTOCOL_VERSION = '2025-11-25'
MCP_BOTS_PATH = 'database/mcp_bots.json'
MCP_MAX_REQUEST_BYTES = 24 * 1024 * 1024
MCP_MAX_PACKAGE_BYTES = 16 * 1024 * 1024
MCP_BOT_SCOPES = {
    'docs:read',
    'forum:read',
    'forum:write',
    'contact:send',
    'packages:create',
    'packages:publish',
}
# ============================================================================
# INITIALISATION FLASK
# ============================================================================

app = Flask(__name__, template_folder='templates', static_folder='static')

# Configuration de l'application
app.config.update(
    SECRET_KEY=SecurityConfig.APP_SECRET,
    MAX_CONTENT_LENGTH=SecurityConfig.MAX_CONTENT_LENGTH,
    JSON_SORT_KEYS=False,
    SESSION_TYPE='filesystem',
    SESSION_PERMANENT=True,
    PERMANENT_SESSION_LIFETIME=timedelta(seconds=SecurityConfig.SESSION_TIMEOUT),
    SESSION_COOKIE_SECURE=SecurityConfig.COOKIE_SECURE,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE=SecurityConfig.COOKIE_SAMESITE,
    SESSION_COOKIE_NAME='zarch_session'
)


def _template_datetime(value):
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
    except ValueError:
        return None


@app.template_filter('timeago')
def timeago_filter(value):
    parsed = _template_datetime(value)
    if not parsed:
        return ''
    now = datetime.now(parsed.tzinfo)
    seconds = max(0, int((now - parsed).total_seconds()))
    if seconds < 60:
        return 'just now'
    for unit, length in (
        ('year', 31_536_000),
        ('month', 2_592_000),
        ('day', 86_400),
        ('hour', 3_600),
        ('minute', 60),
    ):
        count = seconds // length
        if count:
            return f'{count} {unit if count == 1 else unit + "s"} ago'
    return 'just now'


@app.template_filter('datetimeformat')
def datetimeformat_filter(value, date_format='%Y-%m-%d %H:%M'):
    parsed = _template_datetime(value)
    return parsed.strftime(date_format) if parsed else ''


# CORS configuration
CORS_RESOURCES = {
    r"/api/*": {"origins": "*"},
    r"/v5.2/*": {"origins": "*"},
}
if MCP_ALLOWED_ORIGINS:
    CORS_RESOURCES[r"/mcp"] = {
        "origins": sorted(MCP_ALLOWED_ORIGINS),
        "allow_headers": [
            "Authorization",
            "Content-Type",
            "Accept",
            "MCP-Protocol-Version",
            "MCP-Session-Id",
        ],
        "methods": ["POST", "GET", "DELETE", "OPTIONS"],
        "max_age": 600,
    }
CORS(app, resources=CORS_RESOURCES)

# Initialisation du chiffreur Fernet
fernet = Fernet(SecurityConfig.FERNET_KEY.encode())

# Plus besoin de token_serializer, on utilise PyJWT directement
# La ligne suivante est à SUPPRIMER :
# token_serializer = TimedJSONWebSignatureSerializer(SecurityConfig.JWT_SECRET, expires_in=3600)

# ============================================================================
# CONFIGURATION DES LOGS
# ============================================================================

log_handler = logging.handlers.RotatingFileHandler(
    'zarch_security.log', maxBytes=10485760, backupCount=10
)
log_formatter = jsonlogger.JsonFormatter(
    '%(asctime)s %(name)s %(levelname)s %(message)s %(pathname)s %(funcName)s %(lineno)d'
)
log_handler.setFormatter(log_formatter)
log_handler.setLevel(logging.INFO)

app.logger.addHandler(log_handler)
app.logger.setLevel(logging.INFO)

# ============================================================================
# MODÈLES PYDANTIC (Validation des données)
# ============================================================================
def generate_pkce():
    """Génère un code verifier et challenge PKCE"""
    code_verifier = secrets.token_urlsafe(64)
    code_challenge = base64.urlsafe_b64encode(
        hashlib.sha256(code_verifier.encode()).digest()
    ).decode().rstrip('=')
    return code_verifier, code_challenge


class UserLogin(BaseModel):
    username: str
    password: str
    
    @validator('username')
    def validate_username(cls, v):
        if not v or len(v) < 3:
            raise ValueError('Username must be at least 3 characters')
        if not v.isalnum() and '_' not in v:
            raise ValueError('Username can only contain letters, numbers and underscores')
        return v
    
    @validator('password')
    def validate_password(cls, v):
        if len(v) < 8:
            raise ValueError('Password must be at least 8 characters')
        return v

class UserRegister(BaseModel):
    username: str
    email: str
    password: str
    
    @validator('username')
    def validate_username(cls, v):
        if not v or len(v) < 3:
            raise ValueError('Username must be at least 3 characters')
        return v
    
    @validator('email')
    def validate_email(cls, v):
        if '@' not in v or '.' not in v:
            raise ValueError('Invalid email format')
        return v
    
    @validator('password')
    def validate_password(cls, v):
        if len(v) < 8:
            raise ValueError('Password must be at least 8 characters')
        if not any(c.isupper() for c in v):
            raise ValueError('Password must contain at least one uppercase letter')
        if not any(c.islower() for c in v):
            raise ValueError('Password must contain at least one lowercase letter')
        if not any(c.isdigit() for c in v):
            raise ValueError('Password must contain at least one number')
        return v

class PackageUpload(BaseModel):
    name: str
    version: str
    scope: str = 'public'
    release: str = 'r0'
    arch: str = 'x86_64'
    
    @validator('name')
    def validate_name(cls, v):
        if not re.fullmatch(r'[a-z0-9][a-z0-9._-]{0,213}', v or ''):
            raise ValueError('Package name must be lowercase and contain only letters, numbers, ".", "_" or "-"')
        return v
    
    @validator('version')
    def validate_version(cls, v):
        if not v or not _SEMVER_PATTERN.fullmatch(v):
            raise ValueError('Version must follow semantic versioning, for example 1.2.3')
        return v

    @validator('scope')
    def validate_scope(cls, v):
        if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', v or ''):
            raise ValueError('Invalid package scope')
        return v

    @validator('release', 'arch')
    def validate_build_identifier(cls, v):
        if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}', v or ''):
            raise ValueError('Invalid release or architecture')
        return v


_SEMVER_PATTERN = re.compile(
    r'^(?:v)?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)'
    r'(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$'
)


def _package_version_key(package):
    version = str(package.get('version', ''))
    match = _SEMVER_PATTERN.fullmatch(version)
    created_at = str(package.get('created_at', ''))
    if not match:
        return (0, 0, 0, 0, 0, (), created_at, version)

    major, minor, patch, prerelease = match.groups()
    prerelease_key = tuple(
        (0, int(part)) if part.isdigit() else (1, part)
        for part in (prerelease or '').split('.')
    )
    return (
        1, int(major), int(minor), int(patch),
        1 if prerelease is None else 0,
        prerelease_key, created_at, version
    )


def _package_identity(package):
    return (
        str(package.get('scope', 'public')).casefold(),
        str(package.get('name', '')).casefold()
    )


def _canonical_package_records(records):
    if not records:
        return [], None, False

    ordered = sorted(records, key=lambda package: str(package.get('created_at', '')))
    owner = str(ordered[0].get('author', '')).casefold()
    if not owner:
        return [], None, True

    canonical = [
        package for package in records
        if str(package.get('author', '')).casefold() == owner
    ]
    return canonical, ordered[0].get('author'), len(canonical) != len(records)


def _group_packages(packages):
    grouped = {}
    for package in packages:
        if not isinstance(package, dict) or not package.get('name'):
            continue
        grouped.setdefault(_package_identity(package), []).append(package)

    results = []
    for records in grouped.values():
        visible_records, owner, has_conflicts = _canonical_package_records(records)
        if not visible_records:
            continue
        versions = sorted(
            {str(package.get('version', '')) for package in visible_records},
            key=lambda version: _package_version_key({'version': version}),
            reverse=True
        )
        latest = max(visible_records, key=_package_version_key)
        entry = dict(latest)
        entry['author'] = owner
        entry['versions'] = versions
        entry['version_count'] = len(versions)
        entry['downloads'] = sum(int(package.get('downloads', 0) or 0) for package in visible_records)
        entry['created_at'] = min(
            (str(package.get('created_at', '')) for package in visible_records),
            default=''
        )
        entry['updated_at'] = max(
            (str(package.get('updated_at', package.get('created_at', ''))) for package in visible_records),
            default=''
        )
        entry['publisher_conflict'] = has_conflicts
        entry['_version_records'] = visible_records
        results.append(entry)
    return results


def _find_package_group(packages, name, scope=None):
    groups = [
        package for package in _group_packages(packages)
        if str(package.get('name', '')).casefold() == name.casefold()
    ]
    if scope:
        groups = [package for package in groups if str(package.get('scope', '')).casefold() == scope.casefold()]
    elif any(str(package.get('scope', '')).casefold() == 'public' for package in groups):
        groups = [package for package in groups if str(package.get('scope', '')).casefold() == 'public']
    return max(groups, key=_package_version_key) if groups else None


def _select_package_version(package_group, version=None, release=None, arch=None):
    records = package_group.get('_version_records', [])
    matches = [
        package for package in records
        if (version is None or str(package.get('version')) == version)
        and (release is None or str(package.get('release', 'r0')) == release)
        and (arch is None or str(package.get('arch', 'x86_64')) == arch)
    ]
    return max(matches, key=_package_version_key) if matches else None

class CookieManager:
    @staticmethod
    def set_secure_cookie(response, name, value, max_age=3600):
        """Définit un cookie sécurisé avec chiffrement"""
        try:
            if not isinstance(value, str):
                value = str(value)
            
            # Chiffrer la valeur
            encrypted = fernet.encrypt(value.encode()).decode()
            
            # Supprimer l'ancien cookie d'abord (important !)
            response.set_cookie(name, '', expires=0, path='/')
            
            # Définir le nouveau cookie
            response.set_cookie(
                name,
                encrypted,
                max_age=max_age,
                secure=app.config.get('SESSION_COOKIE_SECURE', False),
                httponly=True,
                samesite=app.config.get('SESSION_COOKIE_SAMESITE', 'Lax'),
                path='/'
            )
            app.logger.info(f"[ok] Cookie {name} set successfully")
            return response
        except Exception as e:
            app.logger.error(f"[error] Failed to set cookie {name}: {e}")
            return response
    
    @staticmethod
    def get_secure_cookie(request, name):
        """Récupère et déchiffre un cookie"""
        encrypted = request.cookies.get(name)
        if not encrypted:
            return None
        
        try:
            # Nettoyer la valeur
            encrypted = encrypted.strip()
            
            # Essayer de déchiffrer
            decrypted = fernet.decrypt(encrypted.encode()).decode()
            return decrypted
        except Exception as e:
            app.logger.warning(f"[warning] Failed to decrypt cookie {name}: {str(e)[:50]}")
            # Retourner None silencieusement - l'utilisateur devra se reconnecter
            return None
    
    @staticmethod
    def delete_secure_cookie(response, name):
        """Supprime un cookie"""
        response.set_cookie(name, '', expires=0, path='/')
        app.logger.info(f"[delete]️ Cookie {name} deleted")
        return response
# ============================================================================
# CACHE & PERFORMANCE
# ============================================================================

class CacheManager:
    _cache = {}
    _ttl = 60  # Cache court (1 min)
    
    @staticmethod
    def get(key):
        data = CacheManager._cache.get(key)
        if data:
            value, timestamp = data
            if datetime.now().timestamp() - timestamp < CacheManager._ttl:
                return value
            else:
                del CacheManager._cache[key]
        return None
    
    @staticmethod
    def set(key, value):
        CacheManager._cache[key] = (value, datetime.now().timestamp())
    
    @staticmethod
    def invalidate(pattern):
        keys = [k for k in CacheManager._cache.keys() if pattern in k]
        for k in keys:
            del CacheManager._cache[k]

# ============================================================================
# GITHUB MANAGER (INCHANGÉ - PRÉSERVÉ)
# ============================================================================

class GitHubManager:
    @staticmethod
    def get_headers():
        return {
            'Authorization': f'token {SecurityConfig.GITHUB_TOKEN}',
            'Accept': 'application/vnd.github.v3+json',
            'User-Agent': 'Zarch-Server/5.2'
        }
    
    @staticmethod
    def get_api_url(path=""):
        return f'https://api.github.com/repos/{SecurityConfig.GITHUB_REPO}/contents/{path.lstrip("/")}'
    
    @staticmethod
    def read_from_github(path, default=None, use_cache=True, binary=False):
        cache_key = f"github:{path}:{binary}"
        if use_cache and not binary:
            cached = CacheManager.get(cache_key)
            if cached is not None: return cached
        
        try:
            headers = GitHubManager.get_headers()
            headers['Accept'] = 'application/vnd.github.v3.raw'
            
            resp = requests.get(
                GitHubManager.get_api_url(path), 
                headers=headers, 
                params={'ref': SecurityConfig.GITHUB_BRANCH},
                timeout=45,
                stream=True 
            )
            
            if resp.status_code == 200:
                if binary:
                    return resp.content 
                
                text_content = resp.text
                try:
                    result = json.loads(text_content)
                except json.JSONDecodeError:
                    result = text_content
                
                if use_cache:
                    CacheManager.set(cache_key, result)
                return result
            
            if resp.status_code == 404:
                return default
                
            app.logger.warning(f"GitHub Error {resp.status_code} reading {path}")
            return default

        except Exception as e:
            app.logger.error(f"Read exception {path}: {e}")
            return default
    
    @staticmethod
    def save_to_github(path, content, message="Update"):
        try:
            headers = GitHubManager.get_headers()
            headers['Accept'] = 'application/vnd.github.v3+json'
            
            sha = None
            check_resp = requests.get(
                GitHubManager.get_api_url(path), 
                headers=headers, 
                params={'ref': SecurityConfig.GITHUB_BRANCH}
            )
            if check_resp.status_code == 200:
                sha = check_resp.json().get('sha')
            
            if isinstance(content, (dict, list)):
                content_bytes = json.dumps(content, indent=2).encode('utf-8')
            elif isinstance(content, str):
                content_bytes = content.encode('utf-8')
            else:
                content_bytes = content
            
            data = {
                'message': f'[ZARCH] {message}',
                'content': base64.b64encode(content_bytes).decode('utf-8'),
                'branch': SecurityConfig.GITHUB_BRANCH
            }
            if sha: data['sha'] = sha
            
            r = requests.put(GitHubManager.get_api_url(path), headers=headers, json=data)
            
            if r.status_code in [200, 201]:
                CacheManager.invalidate(f"github:{path}")
                return True
            
            app.logger.error(f"Save Error {r.status_code}: {r.text}")
            return False
        except Exception as e:
            app.logger.error(f"Save Exception {path}: {e}")
            return False
# ============================================================================
# SÉCURITÉ & AUTH AVANCÉE (VERSION CORRIGÉE AVEC PyJWT)
# ============================================================================

class SecurityUtils:
    @staticmethod
    def hash_password(password):
        return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    
    @staticmethod
    def check_password(password, hashed):
        try:
            return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))
        except:
            return False
    
    @staticmethod
    def generate_token(username, role="user"):
        """Génère un token JWT signé avec PyJWT"""
        payload = {
            'username': username,
            'role': role,
            'iat': datetime.utcnow(),
            'exp': datetime.utcnow() + timedelta(seconds=SecurityConfig.TOKEN_EXPIRY)
        }
        token = jwt.encode(payload, SecurityConfig.JWT_SECRET, algorithm='HS256')
        
        # Sauvegarde dans GitHub
        tokens_db = GitHubManager.read_from_github('tokens/tokens.json', {'tokens': []})
        if isinstance(tokens_db, dict) and 'tokens' in tokens_db:
            tokens_db['tokens'] = [t for t in tokens_db['tokens'] if t['username'] != username]
            tokens_db['tokens'].append({
                'token': token,
                'username': username,
                'role': role,
                'created_at': datetime.now().isoformat(),
                'active': True
            })
            GitHubManager.save_to_github('tokens/tokens.json', tokens_db, f"Token {username}")
        
        return token

    @staticmethod
    def generate_personal_token(username, role="user"):
        """Create a revocable, non-expiring personal token for CLI clients.

        The raw credential is returned once. Only its SHA-256 digest is stored
        in the registry data, so a repository read cannot recover the token.
        """
        raw_token = "zhg_" + secrets.token_hex(32)
        digest = hashlib.sha256(raw_token.encode('utf-8')).hexdigest()
        tokens_db = GitHubManager.read_from_github('tokens/tokens.json', {'tokens': []})
        if not isinstance(tokens_db, dict):
            tokens_db = {'tokens': []}
        records = tokens_db.setdefault('tokens', [])
        records.append({
            'token_hash': digest,
            'username': username,
            'role': role,
            'kind': 'personal',
            'created_at': datetime.utcnow().isoformat(),
            'expires_at': None,
            'active': True
        })
        if not GitHubManager.save_to_github('tokens/tokens.json', tokens_db, f"Personal token {username}"):
            raise RuntimeError('Could not save personal token')
        return raw_token

    @staticmethod
    def revoke_personal_token(token):
        """Revoke a personal token without exposing its raw value in storage."""
        digest = hashlib.sha256(token.encode('utf-8')).hexdigest()
        tokens_db = GitHubManager.read_from_github('tokens/tokens.json', {'tokens': []})
        if not isinstance(tokens_db, dict):
            return False
        changed = False
        for record in tokens_db.get('tokens', []):
            if record.get('token_hash') and hmac.compare_digest(record['token_hash'], digest):
                record['active'] = False
                record['revoked_at'] = datetime.utcnow().isoformat()
                changed = True
        if not changed:
            return False
        return GitHubManager.save_to_github('tokens/tokens.json', tokens_db, 'Revoke personal token')

    @staticmethod
    def revoke_personal_tokens_for_user(username):
        """Revoke every personal token owned by one user."""
        tokens_db = GitHubManager.read_from_github('tokens/tokens.json', {'tokens': []})
        if not isinstance(tokens_db, dict):
            return False
        changed = False
        for record in tokens_db.get('tokens', []):
            if record.get('kind') == 'personal' and record.get('username') == username and record.get('active', True):
                record['active'] = False
                record['revoked_at'] = datetime.utcnow().isoformat()
                changed = True
        if not changed:
            return True
        return GitHubManager.save_to_github('tokens/tokens.json', tokens_db, f'Revoke personal tokens for {username}')
    
    @staticmethod
    def validate_token(token):
        """Valide un token JWT avec PyJWT"""
        if token and token.startswith('zhg_'):
            digest = hashlib.sha256(token.encode('utf-8')).hexdigest()
            tokens_db = GitHubManager.read_from_github('tokens/tokens.json', {'tokens': []})
            if isinstance(tokens_db, dict):
                for record in tokens_db.get('tokens', []):
                    stored = record.get('token_hash', '')
                    if stored and hmac.compare_digest(stored, digest) and record.get('active', True):
                        return {
                            'username': record.get('username', ''),
                            'role': record.get('role', 'user'),
                            'token': token,
                            'token_kind': 'personal'
                        }
            return None
        try:
            payload = jwt.decode(token, SecurityConfig.JWT_SECRET, algorithms=['HS256'])
            username = payload.get('username')
            
            # Vérification supplémentaire dans GitHub
            tokens_db = GitHubManager.read_from_github('tokens/tokens.json', {'tokens': []})
            if isinstance(tokens_db, dict):
                for t in tokens_db.get('tokens', []):
                    if t.get('token') == token and t.get('active', True):
                        return {
                            'username': username,
                            'role': t.get('role'),
                            'token': token,
                            'token_kind': 'jwt'
                        }
            return None
        except jwt.ExpiredSignatureError:
            app.logger.warning("Token expired")
            return None
        except jwt.InvalidTokenError as e:
            app.logger.warning(f"Invalid token: {e}")
            return None
    
    @staticmethod
    def sanitize_html(content):
        """Nettoie le HTML pour éviter les XSS"""
        return bleach.clean(
            content,
            tags=['p', 'br', 'strong', 'em', 'u', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
                  'ul', 'ol', 'li', 'code', 'pre', 'blockquote', 'a', 'img', 'hr',
                  'del', 'table', 'thead', 'tbody', 'tfoot', 'tr', 'th', 'td',
                  'div', 'span', 'input', 'sup', 'sub', 'dl', 'dt', 'dd',
                  'figure', 'figcaption', 'caption', 'details', 'summary', 'kbd',
                  'abbr', 'mark'],
            attributes={
                'a': ['href', 'title', 'id', 'class'],
                'img': ['src', 'alt', 'title', 'width', 'height'],
                'h1': ['id'], 'h2': ['id'], 'h3': ['id'],
                'h4': ['id'], 'h5': ['id'], 'h6': ['id'],
                'p': ['class', 'id'],
                'ul': ['class', 'id'], 'ol': ['class', 'id'],
                'li': ['class', 'id'],
                'sup': ['id'],
                'table': ['class'], 'thead': ['class'], 'tbody': ['class'],
                'code': ['class'], 'pre': ['class'],
                'div': ['class'], 'span': ['class'],
                'th': ['align'], 'td': ['align'],
                'input': ['type', 'disabled', 'checked'],
                'abbr': ['title']
            },
            protocols=['http', 'https', 'mailto'],
            strip=True
        )
    
    @staticmethod
    def escape_text(text):
        """Échappe le texte pour éviter l'injection"""
        return escape(str(text))

# ============================================================================
# MARKDOWN RENDERER POUR README
# ============================================================================

class MarkdownRenderer:
    @staticmethod
    def render(text):
        """Convertit le markdown en HTML sécurisé"""
        if not text:
            return ""
        
        # Extensions markdown
        extensions = [
            'extra',
            'codehilite',
            'toc',
            'tables',
            'fenced_code',
            'sane_lists',
            'admonition',
            'nl2br',
            'smarty'
        ]
        
        # Conversion
        html = markdown.markdown(
            text,
            extensions=extensions,
            extension_configs={
                'codehilite': {'guess_lang': False, 'use_pygments': True},
                'toc': {'permalink': True}
            }
        )
        
        # Nettoyage sécurité
        html = SecurityUtils.sanitize_html(html)
        
        return html
    
    @staticmethod
    def extract_from_tar(tar_path):
        """Extrait le README d'un fichier .tar.bool"""
        try:
            with tarfile.open(tar_path, 'r:*') as tar:
                # Chercher README.md ou README
                for member in tar.getmembers():
                    name = member.name.lower()
                    if 'readme' in name and (name.endswith('.md') or '.txt' in name or name == 'readme'):
                        content = tar.extractfile(member).read().decode('utf-8', errors='ignore')
                        return content
                    
                    # Chercher dans doc/docs
                    if 'doc' in name or 'docs' in name:
                        try:
                            f = tar.extractfile(member)
                            if f:
                                content = f.read().decode('utf-8', errors='ignore')
                                if '# ' in content or 'README' in content:
                                    return content
                        except:
                            pass
        except Exception as e:
            app.logger.error(f"Error extracting README: {e}")
        
        return None

# ============================================================================
# MIDDLEWARE DE SÉCURITÉ
# ============================================================================

@app.before_request
def before_request():
    """Middleware exécuté avant chaque requête"""
    # Audit logging
    app.logger.info('Request', extra={
        'method': request.method,
        'path': request.path,
        'ip': request.remote_addr,
        'user_agent': request.user_agent.string[:50]
    })
    
    # Rate limiting simple
    g.request_time = datetime.now()
    
    # Éviter de traiter les routes statiques et de debug
    if request.path.startswith('/static/') or request.path.startswith('/debug/'):
        return
    
    # Vérification du token dans les cookies (avec gestion d'erreur améliorée)
    if not session.get('user'):
        token = CookieManager.get_secure_cookie(request, 'zarch_token')
        if token:
            try:
                user = SecurityUtils.validate_token(token)
                if user:
                    app.logger.info(f"[ok] User {user.get('username')} authenticated via cookie")
                    session['user'] = user
                    session['token'] = token
                else:
                    app.logger.warning("[warning] Invalid token found in cookie")
                    # Le cookie est invalide, on le supprimera dans la réponse
                    g.invalid_cookie = True
            except Exception as e:
                app.logger.error(f"[hot] Error validating token: {e}")
                g.invalid_cookie = True
@app.after_request
def after_request(response):
    """Middleware exécuté après chaque requête"""
    # Ajout des headers de sécurité
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    
    # Nettoyer les cookies invalides si nécessaire
    if hasattr(g, 'invalid_cookie') and g.invalid_cookie:
        CookieManager.delete_secure_cookie(response, 'zarch_token')
        app.logger.info("[delete]️ Removed invalid cookie")
    
    # Audit logging
    duration = (datetime.now() - g.request_time).total_seconds()
    app.logger.info('Response', extra={
        'status': response.status_code,
        'duration': round(duration, 3)
    })
    
    return response
    
# ============================================================================
# DÉCORATEURS DE SÉCURITÉ
# ============================================================================

def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None
        
        # Vérifier dans headers
        authorization = request.headers.get('Authorization', '')
        scheme, separator, credentials = authorization.partition(' ')
        if separator and scheme.lower() == 'bearer':
            token = credentials.strip()
        
        # Vérifier dans cookies
        if not token:
            token = CookieManager.get_secure_cookie(request, 'zarch_token')
        
        if not token:
            return jsonify({'error': 'Token missing'}), 401
        
        user = SecurityUtils.validate_token(token)
        if not user:
            return jsonify({'error': 'Invalid token'}), 401
        
        g.user = user
        return f(*args, **kwargs)
    return decorated

def rate_limit(limit=SecurityConfig.RATE_LIMIT, per=60):
    """Décorateur de rate limiting"""
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            # Implémentation simplifiée
            return f(*args, **kwargs)
        return decorated
    return decorator

# ============================================================================
# FONCTION UTILITAIRE : LECTURE SÉCURISÉE DE JSON DEPUIS GITHUB
# ============================================================================

def safe_read_json(path, default=None):
    """
    Lit un fichier JSON depuis GitHub et garantit un dict en retour.
    Évite les erreurs de type quand GitHub retourne une string au lieu d'un dict.
    
    Args:
        path: Chemin du fichier dans le repo GitHub
        default: Valeur par défaut si le fichier n'existe pas (doit être un dict)
    
    Returns:
        dict: Le contenu parsé (jamais None, jamais une string)
    """
    if default is None:
        default = {}
    
    try:
        data = GitHubManager.read_from_github(path, default)
        
        # Si c'est une string, essayer de parser en JSON
        if isinstance(data, str):
            try:
                data = json.loads(data)
                app.logger.debug(f"[file] Parsed JSON string from {path}")
            except json.JSONDecodeError:
                app.logger.warning(f"[warning] Invalid JSON in {path}, using default")
                return default
        
        # Vérifier que c'est bien un dict
        if not isinstance(data, dict):
            app.logger.warning(f"[warning] Unexpected type for {path}: {type(data).__name__}, using default")
            return default
        
        return data
        
    except Exception as e:
        app.logger.error(f"[error] Error reading {path}: {type(e).__name__}: {str(e)}")
        return default
# ============================================================================
# ROUTES API VERSIONNÉES (/v5.2/)
# ============================================================================

@app.route('/v5.2/auth/login', methods=['POST'])
@rate_limit()
def api_v52_login():
    """Login avec validation Pydantic"""
    try:
        data = request.get_json()
        validated = UserLogin(**data)
        
        db = GitHubManager.read_from_github('database/users.json', {'users': []})
        user = next((u for u in db.get('users', []) if u['username'] == validated.username), None)
        
        valid = False
        if user:
            if SecurityUtils.check_password(validated.password, user['password']):
                valid = True
        
        if valid:
            token = SecurityUtils.generate_token(validated.username, user.get('role', 'user'))
            
            # Session
            session['user'] = user
            session['token'] = token
            session.permanent = True
            
            # Cookie sécurisé (CORRIGÉ)
            response = jsonify({
                'success': True,
                'token': token,
                'username': user['username'],
                'user': {
                    'username': user['username'],
                    'role': user.get('role', 'user'),
                    'created_at': user.get('created_at')
                }
            })
            
            # Définir le cookie
            CookieManager.set_secure_cookie(response, 'zarch_token', token, SecurityConfig.TOKEN_EXPIRY)
            
            app.logger.info(f"User {validated.username} logged in successfully, cookie set")
            
            return response
        
        return jsonify({'error': 'Invalid credentials'}), 401

    except ValidationError as e:
        return jsonify({'error': str(e)}), 400


@app.route('/v5.2/auth/token', methods=['POST'])
@rate_limit()
def api_v52_personal_token():
    """Issue a revocable non-expiring Bearer token for Golem and CI clients."""
    try:
        data = request.get_json(silent=True) or {}
        validated = UserLogin(**data)
        db = GitHubManager.read_from_github('database/users.json', {'users': []})
        user = next((u for u in db.get('users', []) if u.get('username') == validated.username), None)
        if not user or not SecurityUtils.check_password(validated.password, user.get('password', '')):
            return jsonify({'error': 'Invalid credentials'}), 401

        personal_token = SecurityUtils.generate_personal_token(
            validated.username,
            user.get('role', 'user')
        )
        return jsonify({
            'success': True,
            'token': personal_token,
            'token_type': 'Bearer',
            'expires_at': None,
            'username': user['username'],
            'user': {
                'username': user['username'],
                'role': user.get('role', 'user')
            }
        })
    except ValidationError:
        return jsonify({'error': 'Username and password are required'}), 400
    except Exception as exc:
        app.logger.error(f"Personal token issue failed: {type(exc).__name__}: {exc}")
        return jsonify({'error': 'Could not issue personal token'}), 500


@app.route('/v5.2/auth/me', methods=['GET'])
@token_required
def api_v52_auth_me():
    """Return the identity associated with the supplied Bearer token."""
    return jsonify({
        'authenticated': True,
        'username': g.user.get('username', ''),
        'role': g.user.get('role', 'user'),
        'token_kind': g.user.get('token_kind', 'jwt')
    })


@app.route('/v5.2/auth/token/revoke', methods=['POST'])
@token_required
def api_v52_revoke_personal_token():
    """Revoke the personal token supplied in the Authorization header."""
    if g.user.get('token_kind') != 'personal':
        return jsonify({'error': 'Only personal tokens can be revoked here'}), 400
    if not SecurityUtils.revoke_personal_token(g.user.get('token', '')):
        return jsonify({'error': 'Token could not be revoked'}), 404
    return jsonify({'success': True, 'revoked': True})


@app.route('/v5.2/auth/register', methods=['POST'])
@rate_limit()
def api_v52_register():
    """Register avec validation Pydantic"""
    try:
        data = request.get_json()
        validated = UserRegister(**data)
        
        db = GitHubManager.read_from_github('database/users.json', {'users': []})
        if any(u['username'] == validated.username for u in db.get('users', [])):
            return jsonify({'error': 'User already exists'}), 400
        
        hashed = SecurityUtils.hash_password(validated.password)
        new_user = {
            'id': str(uuid.uuid4()),
            'username': validated.username,
            'email': validated.email,
            'password': hashed,
            'role': 'user',
            'created_at': datetime.now().isoformat()
        }
        
        db['users'].append(new_user)
        if GitHubManager.save_to_github('database/users.json', db, f"Reg {validated.username}"):
            token = SecurityUtils.generate_token(validated.username)
            
            # Session
            session['user'] = new_user
            session['token'] = token
            session.permanent = True
            
            # Cookie sécurisé
            response = jsonify({
                'success': True,
                'token': token,
                'user': {
                    'username': validated.username,
                    'role': 'user',
                    'created_at': new_user['created_at']
                }
            })
            
            CookieManager.set_secure_cookie(response, 'zarch_token', token, SecurityConfig.TOKEN_EXPIRY)
            
            return response
            
        return jsonify({'error': 'Save failed'}), 500
        
    except ValidationError as e:
        return jsonify({'error': str(e)}), 400
# =============================================
# ROUTES DISCORD OAUTH2
# ============================================================================

@app.route('/auth/discord')
def auth_discord():
    """Redirige vers Discord pour l'authentification"""
    # Générer PKCE pour sécurité
    code_verifier, code_challenge = generate_pkce()
    
    # Stocker le verifier en session pour vérification later
    session['discord_code_verifier'] = code_verifier
    session['discord_state'] = secrets.token_urlsafe(16)
    
    # Paramètres OAuth2
    params = {
        'client_id': DISCORD_CLIENT_ID,
        'redirect_uri': DISCORD_REDIRECT_URI,
        'response_type': 'code',
        'scope': DISCORD_SCOPE,
        'state': session['discord_state'],
        'code_challenge': code_challenge,
        'code_challenge_method': 'S256',
        'prompt': 'consent'  # Force la demande de consentement
    }
    
    auth_url = f"{DISCORD_API_ENDPOINT}/oauth2/authorize?{urlencode(params)}"
    return redirect(auth_url)

@app.route('/auth/discord/callback')
def auth_discord_callback():
    """Callback après authentification Discord"""
    # Vérifier les paramètres
    code = request.args.get('code')
    state = request.args.get('state')
    error = request.args.get('error')
    
    if error:
        app.logger.error(f"Discord auth error: {error}")
        flash(f'Discord authentication failed: {error}', 'error')
        return redirect('/login')
    
    # Vérifier l'état pour prévenir CSRF
    if not state or state != session.get('discord_state'):
        app.logger.error("Invalid state parameter")
        flash('Invalid authentication state', 'error')
        return redirect('/login')
    
    if not code:
        app.logger.error("No code received")
        flash('No authorization code received', 'error')
        return redirect('/login')
    
    # Récupérer le code verifier
    code_verifier = session.get('discord_code_verifier')
    if not code_verifier:
        app.logger.error("No code verifier found")
        flash('Invalid session', 'error')
        return redirect('/login')
    
    try:
        # Échanger le code contre un token
        token_data = {
            'client_id': DISCORD_CLIENT_ID,
            'client_secret': DISCORD_CLIENT_SECRET,
            'grant_type': 'authorization_code',
            'code': code,
            'redirect_uri': DISCORD_REDIRECT_URI,
            'code_verifier': code_verifier
        }
        
        token_response = requests.post(
            f"{DISCORD_API_ENDPOINT}/oauth2/token",
            data=token_data,
            headers={'Content-Type': 'application/x-www-form-urlencoded'}
        )
        
        if token_response.status_code != 200:
            app.logger.error(f"Token exchange failed: {token_response.text}")
            flash('Failed to get access token', 'error')
            return redirect('/login')
        
        tokens = token_response.json()
        access_token = tokens.get('access_token')
        refresh_token = tokens.get('refresh_token')
        expires_in = tokens.get('expires_in', 604800)
        
        # Récupérer les informations de l'utilisateur Discord
        user_response = requests.get(
            f"{DISCORD_API_ENDPOINT}/users/@me",
            headers={'Authorization': f'Bearer {access_token}'}
        )
        
        if user_response.status_code != 200:
            app.logger.error(f"Failed to get user info: {user_response.text}")
            flash('Failed to get user information', 'error')
            return redirect('/login')
        
        discord_user = user_response.json()
        
        # Récupérer l'email (nécessite scope email)
        email = discord_user.get('email')
        
        # Vérifier si l'utilisateur existe déjà dans notre DB
        db = GitHubManager.read_from_github('database/users.json', {'users': []})
        
        # Chercher l'utilisateur par Discord ID
        existing_user = None
        for u in db.get('users', []):
            if u.get('discord_id') == discord_user['id']:
                existing_user = u
                break
            elif u.get('email') == email and email:
                # Lier le compte Discord à l'utilisateur existant
                u['discord_id'] = discord_user['id']
                u['discord_avatar'] = f"https://cdn.discordapp.com/avatars/{discord_user['id']}/{discord_user['avatar']}.png" if discord_user.get('avatar') else None
                u['discord_username'] = discord_user['username']
                existing_user = u
                break
        
        if existing_user:
            # Mettre à jour les informations
            existing_user['last_login'] = datetime.now().isoformat()
            existing_user['discord_token'] = access_token
            existing_user['discord_refresh_token'] = refresh_token
            existing_user['discord_token_expires'] = (datetime.now() + timedelta(seconds=expires_in)).isoformat()
            
            user = existing_user
            message = f"Welcome back, {user['username']}!"
        else:
            # Créer un nouvel utilisateur
            new_user = {
                'id': str(uuid.uuid4()),
                'username': discord_user['username'],
                'email': email,
                'discord_id': discord_user['id'],
                'discord_username': discord_user['username'],
                'discord_avatar': f"https://cdn.discordapp.com/avatars/{discord_user['id']}/{discord_user['avatar']}.png" if discord_user.get('avatar') else None,
                'discord_token': access_token,
                'discord_refresh_token': refresh_token,
                'discord_token_expires': (datetime.now() + timedelta(seconds=expires_in)).isoformat(),
                'role': 'user',
                'created_at': datetime.now().isoformat(),
                'last_login': datetime.now().isoformat(),
                'provider': 'discord'
            }
            
            db['users'].append(new_user)
            user = new_user
            message = f"Welcome to Zarch Hub, {user['username']}!"
        
        # Sauvegarder dans GitHub
        GitHubManager.save_to_github('database/users.json', db, f"Discord login: {user['username']}")
        
        # Générer notre token JWT
        jwt_token = SecurityUtils.generate_token(user['username'], user.get('role', 'user'))
        
        # Créer la session
        session['user'] = user
        session['token'] = jwt_token
        session.permanent = True
        
        # Nettoyer la session Discord
        session.pop('discord_state', None)
        session.pop('discord_code_verifier', None)
        
        # Créer la réponse avec cookie sécurisé
        response = make_response(redirect('/dashboard'))
        CookieManager.set_secure_cookie(response, 'zarch_token', jwt_token, SecurityConfig.TOKEN_EXPIRY)
        
        flash(message, 'success')
        return response
        
    except Exception as e:
        app.logger.error(f"Discord callback error: {e}")
        flash('An error occurred during Discord authentication', 'error')
        return redirect('/login')

@app.route('/auth/discord/refresh')
@token_required
def auth_discord_refresh():
    """Rafraîchir le token Discord"""
    user = g.user
    if not user.get('discord_refresh_token'):
        return jsonify({'error': 'No refresh token'}), 400
    
    try:
        refresh_data = {
            'client_id': DISCORD_CLIENT_ID,
            'client_secret': DISCORD_CLIENT_SECRET,
            'grant_type': 'refresh_token',
            'refresh_token': user['discord_refresh_token']
        }
        
        response = requests.post(
            f"{DISCORD_API_ENDPOINT}/oauth2/token",
            data=refresh_data,
            headers={'Content-Type': 'application/x-www-form-urlencoded'}
        )
        
        if response.status_code == 200:
            tokens = response.json()
            
            # Mettre à jour l'utilisateur
            db = GitHubManager.read_from_github('database/users.json', {'users': []})
            for u in db['users']:
                if u.get('discord_id') == user.get('discord_id'):
                    u['discord_token'] = tokens['access_token']
                    if 'refresh_token' in tokens:
                        u['discord_refresh_token'] = tokens['refresh_token']
                    u['discord_token_expires'] = (datetime.now() + timedelta(seconds=tokens['expires_in'])).isoformat()
                    break
            
            GitHubManager.save_to_github('database/users.json', db, f"Token refresh: {user['username']}")
            
            return jsonify({'success': True})
        else:
            return jsonify({'error': 'Failed to refresh token'}), 400
            
    except Exception as e:
        app.logger.error(f"Token refresh error: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/auth/discord/revoke')
@token_required
def auth_discord_revoke():
    """Révoquer l'accès Discord"""
    user = g.user
    if not user.get('discord_token'):
        return jsonify({'error': 'No Discord token'}), 400
    
    try:
        # Révoquer le token
        requests.post(
            f"{DISCORD_API_ENDPOINT}/oauth2/token/revoke",
            data={
                'client_id': DISCORD_CLIENT_ID,
                'client_secret': DISCORD_CLIENT_SECRET,
                'token': user['discord_token']
            },
            headers={'Content-Type': 'application/x-www-form-urlencoded'}
        )
        
        # Supprimer les infos Discord de l'utilisateur
        db = GitHubManager.read_from_github('database/users.json', {'users': []})
        for u in db['users']:
            if u.get('discord_id') == user.get('discord_id'):
                u.pop('discord_token', None)
                u.pop('discord_refresh_token', None)
                u.pop('discord_token_expires', None)
                break
        
        GitHubManager.save_to_github('database/users.json', db, f"Token revoke: {user['username']}")
        
        return jsonify({'success': True})
        
    except Exception as e:
        app.logger.error(f"Token revoke error: {e}")
        return jsonify({'error': str(e)}), 500

# ============================================================================
# API ENDPOINTS POUR DISCORD
# ============================================================================

@app.route('/api/v1/user/discord')
@token_required
def api_user_discord():
    """Récupérer les infos Discord de l'utilisateur"""
    user = g.user
    if not user.get('discord_id'):
        return jsonify({'connected': False})
    
    # Vérifier si le token est expiré
    token_expires = user.get('discord_token_expires')
    if token_expires:
        expires = datetime.fromisoformat(token_expires)
        if datetime.now() > expires:
            return jsonify({
                'connected': True,
                'expired': True,
                'user': {
                    'id': user['discord_id'],
                    'username': user.get('discord_username'),
                    'avatar': user.get('discord_avatar')
                }
            })
    
    return jsonify({
        'connected': True,
        'expired': False,
        'user': {
            'id': user['discord_id'],
            'username': user.get('discord_username'),
            'avatar': user.get('discord_avatar')
        }
    })

# ============================================================================
# MISE À JOUR DU TEMPLATE LOGIN.HTML
# ============================================================================

# Ajouter ce bloc dans la section des boutons sociaux
"""
<div class="grid grid-cols-3 gap-3">
    <a href="{{ url_for('auth_discord') }}" 
       class="social-btn discord flex items-center justify-center p-3 border-2 border-gray-200 dark:border-gray-700 rounded-xl hover:border-indigo-500 hover:bg-indigo-50 dark:hover:bg-indigo-900/20 transition-all duration-300 transform hover:scale-105 group">
        <i class="fab fa-discord text-2xl text-indigo-600 group-hover:text-indigo-700 transition-colors"></i>
    </a>
    <!-- Autres boutons sociaux -->
</div>
"""

# ============================================================================
# GESTION DES ERREURS DISCORD
# ============================================================================

@app.errorhandler(401)
def unauthorized_error(e):
    """Gérer les erreurs 401"""
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({'error': 'Unauthorized'}), 401
    flash('Please login to continue', 'info')
    return redirect('/login')

# ============================================================================
# MIDDLEWARE DE VÉRIFICATION DES TOKENS DISCORD
# ============================================================================

@app.before_request
def check_discord_tokens():
    """Vérifie l'expiration des tokens Discord"""
    if session.get('user') and session['user'].get('discord_token_expires'):
        expires = datetime.fromisoformat(session['user']['discord_token_expires'])
        if datetime.now() > expires:
            # Token expiré, essayer de rafraîchir en arrière-plan
            try:
                # Rafraîchissement asynchrone (simplifié)
                app.logger.info(f"Discord token expired for {session['user']['username']}")
                # Laisser le refresh endpoint gérer ça
            except Exception as e:
                app.logger.error(f"Token refresh failed: {e}")
@app.route('/v5.2/package/upload/<scope>/<name>', methods=['POST'])
@token_required
@rate_limit()
def api_v52_upload_package(scope, name):
    """Publish a new immutable version of an existing package."""
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file'}), 400
        
        file = request.files['file']
        version = request.form.get('version', '1.0.0')
        release = request.form.get('release', 'r0')
        arch = request.form.get('arch', 'x86_64')
        
        # Validation
        validated = PackageUpload(
            name=name,
            version=version,
            scope=scope,
            release=release,
            arch=arch
        )
        
        if not file.filename.endswith('.tar.bool'):
            return jsonify({'error': 'Invalid file type, must be .tar.bool'}), 400
        
        temp_dir = tempfile.mkdtemp()
        tar_path = os.path.join(temp_dir, 'upload.tar.bool')
        file.save(tar_path)
        
        try:
            with open(tar_path, 'rb') as f:
                file_content = f.read()
            
            sha256 = hashlib.sha256(file_content).hexdigest()
            db = GitHubManager.read_from_github('database/zenv_hub.json', {'packages': []})
            if not isinstance(db, dict) or not isinstance(db.get('packages'), list):
                app.logger.error("Package index is unavailable or malformed")
                return jsonify({'error': 'Package registry is temporarily unavailable'}), 503

            records = [
                package for package in db['packages']
                if isinstance(package, dict) and _package_identity(package) == (scope.casefold(), name.casefold())
            ]
            canonical_records, owner, _ = _canonical_package_records(records)
            publisher = str(g.user['username'])
            if records and (not owner or owner.casefold() != publisher.casefold()):
                return jsonify({
                    'error': 'Package name is already owned by another publisher',
                    'owner': owner
                }), 409

            existing = next((
                package for package in canonical_records
                if str(package.get('version')) == version
                and str(package.get('release', 'r0')) == release
                and str(package.get('arch', 'x86_64')) == arch
            ), None)
            if existing:
                if existing.get('sha256') == sha256:
                    return jsonify({'success': True, 'package': existing, 'unchanged': True})
                return jsonify({
                    'error': 'This version already exists; publish a new version instead'
                }), 409
            
            entry = {
                'name': name,
                'scope': scope,
                'version': version,
                'release': release,
                'arch': arch,
                'author': publisher,
                'sha256': sha256,
                'size': len(file_content),
                'created_at': datetime.now().isoformat(),
                'updated_at': datetime.now().isoformat(),
                'downloads': 0
            }

            filename = f"{name}-{version}-{release}-{arch}.tar.bool"
            pkg_path = f"packages/{scope}/{name}/{filename}"
            if not GitHubManager.save_to_github(pkg_path, file_content, f"Pkg {name} v{version}"):
                return jsonify({'error': 'Package archive upload failed'}), 502

            db['packages'].append(entry)
            if not GitHubManager.save_to_github('database/zenv_hub.json', db, f"Index {name}"):
                app.logger.error("Package archive uploaded but registry index update failed for %s", name)
                return jsonify({'error': 'Package uploaded but registry index update failed'}), 502
            
            return jsonify({'success': True, 'package': entry})
            
        except Exception as e:
            app.logger.error(f"Upload error: {e}")
            return jsonify({'error': str(e)}), 500
        finally:
            shutil.rmtree(temp_dir)
            
    except ValidationError as e:
        return jsonify({'error': str(e)}), 400

@app.route('/v5.2/package/search', methods=['GET'])
@rate_limit()
def api_v52_search():
    """Search one catalog entry per package, with its published versions."""
    q = request.args.get('q', '').lower()
    db = GitHubManager.read_from_github('database/zenv_hub.json', {'packages': []})

    results = []
    if isinstance(db, dict) and isinstance(db.get('packages'), list):
        for package in _group_packages(db['packages']):
            if q in package['name'].lower() or q in package.get('description', '').lower():
                results.append({
                    'name': SecurityUtils.escape_text(package['name']),
                    'version': SecurityUtils.escape_text(package['version']),
                    'versions': [SecurityUtils.escape_text(v) for v in package['versions']],
                    'author': SecurityUtils.escape_text(package['author']),
                    'downloads': package['downloads'],
                    'scope': package['scope']
                })

    return jsonify({'results': results})

@app.route('/v5.2/package/<name>')
@rate_limit()
def api_v52_package_detail(name):
    """Return one package, its latest build, and the complete version list."""
    version = request.args.get('version')
    scope = request.args.get('scope')
    db = GitHubManager.read_from_github('database/zenv_hub.json', {'packages': []})
    packages = db.get('packages', []) if isinstance(db, dict) else []
    package_group = _find_package_group(packages, name, scope)
    package = _select_package_version(package_group, version) if package_group else None
    if not package or not package_group:
        return jsonify({'error': 'Package not found'}), 404

    readme = None
    filename = f"{name}-{package['version']}-{package.get('release', 'r0')}-{package.get('arch', 'x86_64')}.tar.bool"
    pkg_path = f"packages/{package['scope']}/{name}/{filename}"
    
    content = GitHubManager.read_from_github(pkg_path, default=None, binary=True)
    if content:
        temp_dir = tempfile.mkdtemp()
        temp_path = os.path.join(temp_dir, filename)
        with open(temp_path, 'wb') as f:
            f.write(content)
        
        readme_text = MarkdownRenderer.extract_from_tar(temp_path)
        if readme_text:
            readme = MarkdownRenderer.render(readme_text)
        
        shutil.rmtree(temp_dir)
    
    safe_package = {
        'name': SecurityUtils.escape_text(package['name']),
        'version': SecurityUtils.escape_text(package['version']),
        'versions': [SecurityUtils.escape_text(v) for v in package_group['versions']],
        'release': SecurityUtils.escape_text(package.get('release', 'r0')),
        'arch': SecurityUtils.escape_text(package.get('arch', 'x86_64')),
        'scope': package['scope'],
        'author': SecurityUtils.escape_text(package_group['author']),
        'sha256': package['sha256'],
        'size': package['size'],
        'downloads': package_group['downloads'],
        'created_at': package_group['created_at']
    }
    
    return jsonify({
        'package': safe_package,
        'readme': readme
    })

# ============================================================================
# ROUTES WEB (Pages)
# ============================================================================

@app.route('/')
def index():
    """Page d'accueil"""
    db = GitHubManager.read_from_github('database/zenv_hub.json', {'packages': []})
    
    if not isinstance(db, dict):
        db = {'packages': []}
    
    pkgs = _group_packages(db.get('packages', []))

    total_packages = len(pkgs)
    total_downloads = sum(p.get('downloads', 0) for p in pkgs)
    total_authors = len(set(p.get('author') for p in pkgs if p.get('author')))

    public_packages = [p for p in pkgs if p.get('scope') == 'public']
    public_packages.sort(key=lambda x: x.get('updated_at', ''), reverse=True)
    recent_packages = public_packages[:6]
    
    return render_template('index.html',
                         total_packages=total_packages,
                         total_downloads=total_downloads,
                         total_authors=total_authors,
                         packages=recent_packages,
                         now=datetime.now())





# ============================================================================
# ROUTE DOCUMENTATION GOSCRIPT (depuis GitHub)
# ============================================================================

@app.route('/goscript/doc')
def goscript_doc():
    """Serve the full Goscript documentation from the GitHub README"""
    try:
        app.logger.info("[docs] Fetching Goscript documentation from GitHub...")
        
        # Attempt 1: Read from GitHub repository (configured branch)
        app.logger.debug("[search] Attempt 1: Reading docs/README-GOSCRIPT.md from configured branch...")
        readme_content = GitHubManager.read_from_github(
            'docs/README-GOSCRIPT.md',
            default=None
        )
        
        if readme_content is not None:
            app.logger.debug("[ok] Found docs/README-GOSCRIPT.md via GitHubManager")
        else:
            # Attempt 2: Try root of the repo
            app.logger.debug("[search] Attempt 2: Trying README-GOSCRIPT.md at repo root...")
            readme_content = GitHubManager.read_from_github(
                'README-GOSCRIPT.md',
                default=None
            )
            
            if readme_content is not None:
                app.logger.debug("[ok] Found README-GOSCRIPT.md at repo root")
        
        if readme_content is None:
            # Attempt 3: Direct raw GitHub API on the configured branch
            raw_url = f"https://raw.githubusercontent.com/{SecurityConfig.GITHUB_REPO}/{SecurityConfig.GITHUB_BRANCH}/docs/README-GOSCRIPT.md"
            app.logger.debug(f"[search] Attempt 3: Fetching from raw URL on configured branch: {raw_url}")
            
            import requests as req
            resp = req.get(raw_url, timeout=10)
            
            if resp.status_code == 200:
                readme_content = resp.text
                app.logger.debug(f"[ok] Fetched from raw URL ({len(readme_content)} bytes)")
            else:
                # Attempt 4: Try the 'main' branch as last resort
                raw_url = f"https://raw.githubusercontent.com/{SecurityConfig.GITHUB_REPO}/main/docs/README-GOSCRIPT.md"
                app.logger.debug(f"[search] Attempt 4: Trying main branch: {raw_url}")
                
                resp = req.get(raw_url, timeout=10)
                if resp.status_code == 200:
                    readme_content = resp.text
                    app.logger.debug(f"[ok] Fetched from main branch ({len(readme_content)} bytes)")
                else:
                    app.logger.warning(f"[error] All fetch attempts failed. Last status: {resp.status_code}")
        
        # If we still have nothing, return 404
        if readme_content is None:
            app.logger.error("[error] Goscript documentation not found. Please ensure docs/README-GOSCRIPT.md exists in the repository.")
            abort(404, description="Goscript documentation not found. The file docs/README-GOSCRIPT.md does not exist in the repository.")
        
        # Clean content if it's a dict (accidental JSON parsing)
        if isinstance(readme_content, dict):
            app.logger.debug("[warning] Content was parsed as JSON dict, extracting raw content...")
            readme_content = readme_content.get('content', '') or str(readme_content)
        
        if isinstance(readme_content, str):
            app.logger.debug(f"[file] Processing markdown content ({len(readme_content)} characters, {readme_content.count(chr(10)) + 1} lines)")
        
        # Render markdown to HTML
        app.logger.debug("[design]️ Rendering markdown to HTML...")
        readme_html = MarkdownRenderer.render(readme_content)
        app.logger.debug(f"[ok] Markdown rendered successfully ({len(readme_html)} bytes of HTML)")
        
        app.logger.info(f"[docs] Serving Goscript documentation ({len(readme_content)} chars)")
        
        return render_template('goscript_doc.html',
                             readme_html=readme_html,
                             readme_raw=readme_content,
                             now=datetime.now(),
                             user=session.get('user'))
    
    except Exception as e:
        app.logger.error(f"[error] Goscript doc error: {type(e).__name__}: {str(e)}")
        app.logger.debug(f"Stack trace: {e.__traceback__}")
        abort(500, description=f"Error loading documentation: {str(e)}")


# ============================================================================
# ROUTE API POUR LES DÉPENDANCES D'UN PACKAGE
# ============================================================================

@app.route('/api/v1/package/<name>/dependencies')
def api_package_dependencies(name):
    """Return package dependencies extracted from Manifest.toml"""
    try:
        app.logger.debug(f"[package] Fetching dependencies for package: {name}")
        
        db = safe_read_json('database/zenv_hub.json', {'packages': []})
        
        if not isinstance(db, dict):
            app.logger.warning(f"[warning] DB is not a dict, type: {type(db)}")
            db = {'packages': []}
        
        package_group = _find_package_group(
            db.get('packages', []),
            name,
            request.args.get('scope')
        )
        package = _select_package_version(
            package_group,
            request.args.get('version'),
            request.args.get('release'),
            request.args.get('arch')
        ) if package_group else None
        
        if not package:
            app.logger.warning(f"[warning] Package '{name}' not found in zenv_hub.json")
            return jsonify({'dependencies': [], 'dev_dependencies': []})
        
        app.logger.debug(f"[package] Found package: {name} v{package.get('version')} (scope: {package.get('scope')})")
        
        # Build filename and path
        filename = f"{name}-{package['version']}-{package.get('release', 'r0')}-{package.get('arch', 'x86_64')}.tar.bool"
        pkg_path = f"packages/{package['scope']}/{name}/{filename}"
        
        app.logger.debug(f"[search] Looking for package archive: {pkg_path}")
        
        content = GitHubManager.read_from_github(pkg_path, default=None, binary=True)
        deps = []
        dev_deps = []
        dev_preinstall = {}
        
        if content:
            app.logger.debug(f"[ok] Package archive found ({len(content)} bytes), extracting Manifest.toml...")
            
            temp_dir = tempfile.mkdtemp()
            temp_path = os.path.join(temp_dir, filename)
            
            try:
                with open(temp_path, 'wb') as f:
                    f.write(content)
                
                manifest_found = False
                with tarfile.open(temp_path, 'r:*') as tar:
                    for member in tar.getmembers():
                        # Chercher Manifest.toml PEU IMPORTE le chemin
                        member_name = member.name.lower()
                        if member_name.endswith('manifest.toml') or member_name == 'manifest.toml':
                            manifest_found = True
                            app.logger.debug(f"[file] Found Manifest.toml at: {member.name}")
                            
                            manifest_content = tar.extractfile(member).read().decode('utf-8', errors='ignore')
                            app.logger.debug(f"[file] Manifest.toml content ({len(manifest_content)} bytes):\n{manifest_content[:500]}")
                            
                            try:
                                manifest_data = tomllib.loads(manifest_content)
                                dev_section = manifest_data.get('dev', {})
                                if isinstance(dev_section, dict):
                                    entries = dev_section.get('preinstall', {})
                                    if isinstance(entries, dict):
                                        dev_preinstall = {
                                            str(name): [item for item in files if isinstance(item, str)]
                                            for name, files in entries.items() if isinstance(files, list)
                                        }
                            except tomllib.TOMLDecodeError:
                                app.logger.warning("Invalid TOML in package manifest")
                            
                            # Parser le TOML
                            current_section = ''
                            
                            for line in manifest_content.split('\n'):
                                line = line.strip()
                                
                                # Skip comments and empty lines
                                if not line or line.startswith('#'):
                                    continue
                                
                                # Section header
                                if line.startswith('['):
                                    current_section = line.strip('[]').strip()
                                    app.logger.debug(f"  [open] Section: [{current_section}]")
                                    continue
                                
                                # Parse key = value
                                if '=' in line:
                                    key, val = line.split('=', 1)
                                    key = key.strip().strip('"').strip("'")
                                    val = val.strip().strip('"').strip("'")
                                    
                                    if current_section == 'dependencies':
                                        deps.append({
                                            'name': key,
                                            'version': val,
                                            'dev': False
                                        })
                                        app.logger.debug(f"  [package] Production dependency: {key} = {val}")
                                    
                                    elif current_section in ('dev-dependencies', 'dev.dependencies', 'dev.dependance'):
                                        dev_deps.append({
                                            'name': key,
                                            'version': val,
                                            'dev': True
                                        })
                                        app.logger.debug(f"  [tools]️ Dev dependency: {key} = {val}")
                
                if not manifest_found:
                    app.logger.warning(f"[warning] No Manifest.toml found in archive for {name}")
                    # Lister le contenu de l'archive pour debug
                    with tarfile.open(temp_path, 'r:*') as tar:
                        app.logger.debug(f"[list] Archive contents for {name}:")
                        for m in tar.getmembers()[:20]:  # 20 premiers fichiers
                            app.logger.debug(f"    {m.name}")
                
            except tarfile.ReadError as e:
                app.logger.warning(f"[warning] Failed to read tar archive for {name}: {e}")
            except Exception as e:
                app.logger.error(f"[error] Error processing archive for {name}: {type(e).__name__}: {e}")
            finally:
                shutil.rmtree(temp_dir, ignore_errors=True)
                app.logger.debug(f"[cleanup] Cleaned up temp directory: {temp_dir}")
        else:
            app.logger.warning(f"[warning] Package archive not found at: {pkg_path}")
        
        app.logger.info(f"[stats] Dependencies for {name}: {len(deps)} production, {len(dev_deps)} dev")
        
        return jsonify({
            'dependencies': deps,
            'dev_dependencies': dev_deps,
            'dev_preinstall': dev_preinstall
        })
    
    except Exception as e:
        app.logger.error(f"[error] Dependencies API error for {name}: {type(e).__name__}: {str(e)}")
        return jsonify({'dependencies': [], 'dev_dependencies': [], 'error': str(e)})
# ============================================================================
# ROUTE API POUR LES REVIEWS D'UN PACKAGE
# ============================================================================

@app.route('/api/v1/package/<name>/reviews')
def api_package_reviews(name):
    """Return all reviews for a package"""
    try:
        app.logger.debug(f"[star] Fetching reviews for package: {name}")
        
        reviews_db = safe_read_json(f'reviews/{name}.json', {'reviews': [], 'average': 0})
        
        if not isinstance(reviews_db, dict):
            app.logger.warning(f"[warning] Reviews DB for {name} is not a dict, type: {type(reviews_db)}")
            reviews_db = {'reviews': [], 'average': 0}
        
        review_count = len(reviews_db.get('reviews', []))
        average = reviews_db.get('average', 0)
        
        app.logger.debug(f"[stats] Reviews for {name}: {review_count} reviews, average: {average}")
        
        return jsonify({
            'reviews': reviews_db.get('reviews', []),
            'average': average,
            'count': review_count
        })
    
    except Exception as e:
        app.logger.error(f"[error] Reviews API error for {name}: {type(e).__name__}: {str(e)}")
        app.logger.debug(f"Stack trace: {e.__traceback__}")
        return jsonify({'reviews': [], 'average': 0, 'count': 0, 'error': str(e)})


# ============================================================================
# ROUTE POUR AJOUTER UNE REVIEW (POST)
# ============================================================================

@app.route('/api/v1/package/<name>/review', methods=['POST'])
@token_required
def api_add_review(name):
    """Add or update a review for a package"""
    try:
        user = g.user
        username = user.get('username', 'unknown')
        
        app.logger.info(f"[star] {username} is submitting a review for: {name}")
        
        data = request.get_json()
        
        if not data:
            app.logger.warning(f"[warning] No JSON data in review request for {name}")
            return jsonify({'error': 'No data provided'}), 400
        
        rating = data.get('rating', 0)
        comment = data.get('comment', '').strip()
        
        app.logger.debug(f"[note] Review data - rating: {rating}, comment length: {len(comment)}")
        
        # Validate rating
        if not rating or not isinstance(rating, (int, float)) or rating < 1 or rating > 5:
            app.logger.warning(f"[warning] Invalid rating from {username}: {rating}")
            return jsonify({'error': 'Rating must be between 1 and 5'}), 400
        
        rating = int(rating)
        
        # Load existing reviews
        app.logger.debug(f"[open] Loading existing reviews for {name}...")
        reviews_db = safe_read_json(f'reviews/{name}.json', {'reviews': [], 'average': 0})
        
        if not isinstance(reviews_db, dict):
            reviews_db = {'reviews': [], 'average': 0}
        
        existing_reviews = reviews_db.get('reviews', [])
        app.logger.debug(f"[stats] Existing reviews: {len(existing_reviews)}")
        
        # Check if user already reviewed this package
        updated = False
        for i, r in enumerate(existing_reviews):
            if r.get('username') == username:
                old_rating = r.get('rating', 0)
                # Update existing review
                existing_reviews[i]['rating'] = rating
                existing_reviews[i]['comment'] = comment
                existing_reviews[i]['updated_at'] = datetime.now().isoformat()
                updated = True
                app.logger.info(f"[edit]️ Updated existing review by {username} for {name} (rating: {old_rating} → {rating})")
                break
        
        if not updated:
            # Add new review
            new_review = {
                'id': str(uuid.uuid4()),
                'username': username,
                'rating': rating,
                'comment': comment,
                'created_at': datetime.now().isoformat(),
                'updated_at': datetime.now().isoformat()
            }
            existing_reviews.append(new_review)
            app.logger.info(f"[add] New review by {username} for {name} (rating: {rating})")
        
        reviews_db['reviews'] = existing_reviews
        
        # Recalculate average
        if existing_reviews:
            total = sum(r.get('rating', 0) for r in existing_reviews)
            new_average = round(total / len(existing_reviews), 1)
            reviews_db['average'] = new_average
            app.logger.debug(f"[stats] New average rating for {name}: {new_average} ({len(existing_reviews)} reviews)")
        else:
            reviews_db['average'] = 0
            app.logger.debug(f"[stats] No reviews for {name}, average reset to 0")
        
        # Save to GitHub
        app.logger.debug(f"[save] Saving reviews to GitHub: reviews/{name}.json")
        save_success = GitHubManager.save_to_github(
            f'reviews/{name}.json',
            reviews_db,
            f"Review by {username} for {name} (rating: {rating})"
        )
        
        if save_success:
            app.logger.info(f"[ok] Review saved successfully for {name} by {username}")
        else:
            app.logger.error(f"[error] Failed to save review for {name} to GitHub")
            return jsonify({'error': 'Failed to save review'}), 500
        
        return jsonify({
            'success': True,
            'average': reviews_db['average'],
            'count': len(existing_reviews),
            'updated': updated
        })
    
    except Exception as e:
        app.logger.error(f"[error] Add review error for {name} by {g.user.get('username', 'unknown') if hasattr(g, 'user') else 'unknown'}: {type(e).__name__}: {str(e)}")
        app.logger.debug(f"Stack trace: {e.__traceback__}")
        return jsonify({'error': str(e)}), 500






@app.route('/api/v1/package/<name>/rating')
def get_rating(name):
    """Récupérer la note moyenne"""
    reviews_db = GitHubManager.read_from_github(f'reviews/{name}.json', {'reviews': [], 'average': 0})
    return jsonify({
        'average': reviews_db['average'],
        'count': len(reviews_db['reviews'])
    })


@app.route('/packages')
def packages_page():
    """Render a compact, single-entry-per-package registry."""
    page = request.args.get('page', 1, type=int)
    per_page = 12
    query = request.args.get('q', '').strip().lower()
    sort = request.args.get('sort', 'recent')
    scope_filter = request.args.get('scope', 'all')

    try:
        db = GitHubManager.read_from_github('database/zenv_hub.json', {'packages': []})
        if not isinstance(db, dict) or not isinstance(db.get('packages'), list):
            raise ValueError('Package index is unavailable or malformed')

        packages = _group_packages(db['packages'])
        total_packages = len(packages)
        total_downloads = sum(package.get('downloads', 0) for package in packages)
        total_authors = len({str(package.get('author', '')).casefold() for package in packages if package.get('author')})
        scopes = sorted({package.get('scope', 'public') for package in packages})

        if scope_filter != 'all':
            packages = [package for package in packages if package.get('scope') == scope_filter]

        if query:
            packages = [
                package for package in packages
                if query in package.get('name', '').lower()
                or query in package.get('description', '').lower()
                or query in str(package.get('author', '')).lower()
            ]

        if sort == 'downloads':
            packages.sort(key=lambda package: package.get('downloads', 0), reverse=True)
        elif sort == 'name':
            packages.sort(key=lambda package: package.get('name', '').lower())
        elif sort == 'name_desc':
            packages.sort(key=lambda package: package.get('name', '').lower(), reverse=True)
        else:
            packages.sort(key=lambda package: package.get('updated_at', ''), reverse=True)

        total_results = len(packages)
        total_pages = (total_results + per_page - 1) // per_page
        page = max(1, min(page, max(total_pages, 1)))
        start = (page - 1) * per_page
        paginated_packages = packages[start:start + per_page]

        return render_template('packages.html',
            packages=paginated_packages,
            total_packages=total_packages,
            total_downloads=total_downloads,
            total_authors=total_authors,
            total_results=total_results,
            total_pages=total_pages,
            page=page,
            query=query,
            sort=sort,
            scope=scope_filter,
            scopes=scopes
        )

    except Exception as e:
        app.logger.error(f"Packages page error: {e}")
        return 'Le registre de paquets est temporairement indisponible.', 503

@app.route('/api/v1/packages/search')
def api_packages_search():
    """API endpoint pour la recherche en temps réel"""
    query = request.args.get('q', '').strip().lower()
    
    if not query or len(query) < 2:
        return jsonify({'results': []})
    
    db = GitHubManager.read_from_github('database/zenv_hub.json', {'packages': []})
    raw_packages = db.get('packages', []) if isinstance(db, dict) else []
    results = []
    for package in _group_packages(raw_packages):
        if query in package.get('name', '').lower() or query in package.get('description', '').lower():
            results.append({
                'name': package.get('name'),
                'version': package.get('version'),
                'versions': package.get('versions', []),
                'author': package.get('author'),
                'downloads': package.get('downloads', 0),
                'scope': package.get('scope', 'public'),
                'url': url_for('package_detail_page', name=package.get('name'), scope=package.get('scope', 'public'))
            })
            if len(results) >= 10:
                break

    return jsonify({'results': results})


@app.route('/api/v1/markdown/preview', methods=['POST'])
def api_markdown_preview():
    if not session.get('user'):
        return jsonify({'error': 'Login required'}), 401

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get('markdown'), str):
        return jsonify({'error': 'A markdown string is required'}), 400

    source = payload['markdown']
    if len(source) > 20_000:
        return jsonify({'error': 'Markdown preview is limited to 20,000 characters'}), 413

    return jsonify({'html': MarkdownRenderer.render(source)})


@app.route('/package/<name>')
def package_detail_page(name):
    """Render the package page and its published version history."""
    version = request.args.get('version')
    scope = request.args.get('scope')
    db = GitHubManager.read_from_github('database/zenv_hub.json', {'packages': []})
    packages = db.get('packages', []) if isinstance(db, dict) else []
    package_group = _find_package_group(packages, name, scope)
    selected = _select_package_version(
        package_group,
        version,
        request.args.get('release'),
        request.args.get('arch')
    ) if package_group else None
    if not package_group or not selected:
        abort(404, description="Package not found")

    readme_html = ''
    package_documents = []
    filename = f"{name}-{selected['version']}-{selected.get('release', 'r0')}-{selected.get('arch', 'x86_64')}.tar.bool"
    pkg_path = f"packages/{selected['scope']}/{name}/{filename}"

    content = GitHubManager.read_from_github(pkg_path, default=None, binary=True)
    if content:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = os.path.join(temp_dir, filename)
            with open(temp_path, 'wb') as f:
                f.write(content)

            # Show project documents included in this exact package version.
            document_names = {
                'license': 'License', 'license.md': 'License', 'license.txt': 'License',
                'contributing.md': 'Contributing', 'contributing': 'Contributing',
                'code_of_conduct.md': 'Code of conduct', 'code-of-conduct.md': 'Code of conduct',
                'codeofconduct.md': 'Code of conduct', 'security.md': 'Security',
            }
            with tarfile.open(temp_path, 'r:*') as archive:
                seen = set()
                for member in archive.getmembers():
                    parts = member.name.replace('\\', '/').strip('/').split('/')
                    if not member.isfile() or len(parts) > 2 or any(p == '..' for p in parts):
                        continue
                    key = parts[-1].lower()
                    if key not in document_names or document_names[key] in seen or member.size > 262144:
                        continue
                    stream = archive.extractfile(member)
                    if stream is None:
                        continue
                    text = stream.read().decode('utf-8', errors='replace')
                    package_documents.append({
                        'title': document_names[key],
                        'html': MarkdownRenderer.render(text) if key.endswith('.md') else '',
                        'text': text,
                    })
                    seen.add(document_names[key])
            readme_text = MarkdownRenderer.extract_from_tar(temp_path)
            if readme_text:
                readme_html = MarkdownRenderer.render(readme_text)

    return render_template(
        'package_detail.html',
        package=package_group,
        selected=selected,
        readme_html=readme_html,
        package_documents=package_documents,
        versions=sorted(
            package_group.get('_version_records', []),
            key=_package_version_key,
            reverse=True
        )
    )

@app.route('/docs')
def docs_page():
    """Page de documentation"""
    return render_template('docs.html')

@app.route('/upload')
def upload_page():
    """Page d'upload"""
    user = session.get('user')
    if not user:
        flash('Please login to upload packages', 'info')
        return redirect('/login')
    return render_template('upload.html', user=user)

@app.route('/dashboard')
@token_required
def dashboard_page():
    """Dashboard minimal compatible avec le template"""
    user = g.user
    username = user['username']
    
    try:
        # =====================================================================
        # 1. CHARGER LES PACKAGES DE L'UTILISATEUR
        # =====================================================================
        packages_db = GitHubManager.read_from_github('database/zenv_hub.json', {'packages': []})
        all_packages = packages_db.get('packages', [])
        
        # Filtrer les packages de l'utilisateur
        user_packages = []
        for pkg in all_packages:
            if pkg.get('author') == username:
                # Créer une copie sécurisée avec toutes les clés nécessaires
                safe_pkg = {
                    'name': pkg.get('name', 'unknown'),
                    'version': pkg.get('version', '0.0.0'),
                    'scope': pkg.get('scope', 'public'),
                    'downloads': pkg.get('downloads', 0),
                    'created_at': pkg.get('created_at'),
                    'size': pkg.get('size', 0),
                    'description': pkg.get('description', '')
                }
                user_packages.append(safe_pkg)
        
        # =====================================================================
        # 2. CALCULER LES STATISTIQUES
        # =====================================================================
        total_packages = len(user_packages)
        total_downloads = sum(p.get('downloads', 0) for p in user_packages)
        
        # Date d'inscription (avec fallback)
        member_since = user.get('created_at', '2026-01-01')
        if member_since and len(member_since) > 10:
            member_since = member_since[:10]
        
        stats = {
            'packages': total_packages,
            'downloads': total_downloads,
            'member_since': member_since
        }
        
        # =====================================================================
        # 3. LOG POUR DÉBOGAGE
        # =====================================================================
        app.logger.info(f"Dashboard loaded for {username}: {total_packages} packages, {total_downloads} downloads")
        
        # =====================================================================
        # 4. RENDU DU TEMPLATE
        # =====================================================================
        return render_template('dashboard.html',
                             user=user,
                             user_packages=user_packages,
                             stats=stats)
    
    except Exception as e:
        app.logger.error(f"Dashboard error for {username}: {str(e)}")
        
        # Statistiques par défaut en cas d'erreur
        default_stats = {
            'packages': 0,
            'downloads': 0,
            'member_since': user.get('created_at', '2026-01-01')[:10] if user.get('created_at') else '2026-01-01'
        }
        
        # Afficher l'erreur à l'utilisateur (optionnel)
        flash('Unable to load some dashboard data', 'warning')
        
        return render_template('dashboard.html',
                             user=user,
                             user_packages=[],
                             stats=default_stats)
@app.route('/login')
def login_page():
    """Page de connexion"""
    if session.get('user'):
        return redirect('/dashboard')
    return render_template('login.html')

@app.route('/register')
def register_page():
    """Page d'inscription"""
    if session.get('user'):
        return redirect('/dashboard')
    return render_template('register.html')

@app.route('/logout')
def logout():
    """Déconnexion"""
    session.clear()
    response = make_response(redirect('/'))
    CookieManager.delete_secure_cookie(response, 'zarch_token')
    flash('You have been logged out successfully', 'success')
    return response

@app.route('/stats')
def stats_page():
    """Page de statistiques"""
    db = GitHubManager.read_from_github('database/zenv_hub.json', {'packages': []})
    if not isinstance(db, dict):
        db = {'packages': []}
    
    packages = db.get('packages', [])
    
    stats = {
        'total_packages': len(packages),
        'total_downloads': sum(p.get('downloads', 0) for p in packages),
        'public_packages': len([p for p in packages if p.get('scope') == 'public']),
        'private_packages': len([p for p in packages if p.get('scope') == 'private']),
        'total_authors': len(set(p.get('author') for p in packages if p.get('author')))
    }
    
    return render_template('stats.html', stats=stats)

@app.route('/status')
def status_page():
    """Page de statut"""
    return render_template('status.html')

@app.route('/privacy')
def privacy_page():
    """Page de confidentialité"""
    return render_template('privacy.html')

@app.route('/terms')
def terms_page():
    """Page des conditions"""
    return render_template('terms.html')

@app.route('/contact', methods=['GET', 'POST'])
def contact_page():
    if request.method == 'GET':
        return render_template('contact.html', contact_email=CONTACT_EMAIL, form_data={})

    form_data = {
        'name': request.form.get('name', ''),
        'email': request.form.get('email', ''),
        'subject': request.form.get('subject', ''),
        'message': request.form.get('message', ''),
    }
    if request.form.get('website', '').strip():
        return render_template(
            'contact.html', contact_email=CONTACT_EMAIL, form_data={}, error='Invalid submission.'
        ), 400

    now = datetime.now().timestamp()
    last_sent = session.get('contact_last_sent', 0)
    if isinstance(last_sent, (int, float)) and now - last_sent < 30:
        return render_template(
            'contact.html', contact_email=CONTACT_EMAIL, form_data=form_data,
            error='Please wait 30 seconds before sending another message.',
        ), 429

    try:
        send_contact_email(
            form_data['name'],
            form_data['email'],
            form_data['subject'],
            form_data['message'],
            CONTACT_EMAIL,
        )
    except ValueError as error:
        return render_template(
            'contact.html', contact_email=CONTACT_EMAIL, form_data=form_data, error=str(error)
        ), 400
    except ContactDeliveryError:
        app.logger.exception('Contact message delivery failed.')
        return render_template(
            'contact.html',
            contact_email=CONTACT_EMAIL,
            form_data=form_data,
            error=f'Email delivery is unavailable. Please write to {CONTACT_EMAIL} directly.',
        ), 503

    session['contact_last_sent'] = now
    flash('Your message was sent successfully.', 'success')
    return redirect('/contact')

@app.route('/api/docs')
def api_docs_page():
    """Documentation API"""
    return render_template('api_docs.html')

@app.route('/docs/mcp')
def mcp_docs_page():
    return render_template('mcp_docs.html', contact_email=CONTACT_EMAIL)

class MCPToolError(Exception):
    pass


MCP_TOOLS = [
    {
        'name': 'forum.search_topics',
        'title': 'Search forum topics',
        'description': 'Search public Zarch Hub forum topics by title or content.',
        'inputSchema': {
            'type': 'object',
            'properties': {
                'query': {'type': 'string', 'maxLength': 200},
                'limit': {'type': 'integer', 'minimum': 1, 'maximum': 20},
            },
            'additionalProperties': False,
        },
        'annotations': {'readOnlyHint': True},
    },
    {
        'name': 'forum.get_topic',
        'title': 'Read a forum topic',
        'description': 'Read a public forum topic and its latest replies by slug.',
        'inputSchema': {
            'type': 'object',
            'properties': {'slug': {'type': 'string', 'minLength': 1, 'maxLength': 100}},
            'required': ['slug'],
            'additionalProperties': False,
        },
        'annotations': {'readOnlyHint': True},
    },
    {
        'name': 'forum.create_topic',
        'title': 'Create a forum topic',
        'description': 'Publish a Markdown topic as the configured Golem assistant account.',
        'inputSchema': {
            'type': 'object',
            'properties': {
                'title': {'type': 'string', 'minLength': 10, 'maxLength': 200},
                'category': {'type': 'string', 'minLength': 1, 'maxLength': 40},
                'content': {'type': 'string', 'minLength': 20, 'maxLength': 20000},
                'tags': {
                    'type': 'array',
                    'items': {'type': 'string', 'maxLength': 30},
                    'maxItems': 5,
                },
            },
            'required': ['title', 'category', 'content'],
            'additionalProperties': False,
        },
        'annotations': {'readOnlyHint': False, 'destructiveHint': False},
    },
    {
        'name': 'forum.reply',
        'title': 'Reply to a forum topic',
        'description': 'Publish a Markdown reply as the configured Golem assistant account.',
        'inputSchema': {
            'type': 'object',
            'properties': {
                'slug': {'type': 'string', 'minLength': 1, 'maxLength': 100},
                'content': {'type': 'string', 'minLength': 10, 'maxLength': 20000},
            },
            'required': ['slug', 'content'],
            'additionalProperties': False,
        },
        'annotations': {'readOnlyHint': False, 'destructiveHint': False},
    },
    {
        'name': 'contact.send_message',
        'title': 'Send a contact message',
        'description': f'Send a message to {CONTACT_EMAIL}. The sender email is used as Reply-To.',
        'inputSchema': {
            'type': 'object',
            'properties': {
                'name': {'type': 'string', 'minLength': 1, 'maxLength': 100},
                'email': {'type': 'string', 'format': 'email', 'maxLength': 254},
                'subject': {'type': 'string', 'minLength': 1, 'maxLength': 150},
                'message': {'type': 'string', 'minLength': 10, 'maxLength': 5000},
            },
            'required': ['name', 'email', 'subject', 'message'],
            'additionalProperties': False,
        },
        'annotations': {'readOnlyHint': False, 'destructiveHint': False},
    },
    {
        'name': 'bots.register',
        'title': 'Register an assistant bot',
        'description': 'Create a bot identity and issue its one-time Bearer token. Administrator only.',
        'inputSchema': {
            'type': 'object',
            'properties': {
                'label': {'type': 'string', 'minLength': 2, 'maxLength': 48},
                'scopes': {
                    'type': 'array',
                    'items': {'type': 'string', 'enum': sorted(MCP_BOT_SCOPES)},
                    'minItems': 1,
                    'maxItems': len(MCP_BOT_SCOPES),
                    'uniqueItems': True,
                },
            },
            'required': ['label', 'scopes'],
            'additionalProperties': False,
        },
        'annotations': {'readOnlyHint': False, 'destructiveHint': False},
    },
    {
        'name': 'bots.list',
        'title': 'List assistant bots',
        'description': 'List bot IDs, labels, permissions, and status. Administrator only.',
        'inputSchema': {'type': 'object', 'properties': {}, 'additionalProperties': False},
        'annotations': {'readOnlyHint': True},
    },
    {
        'name': 'bots.revoke',
        'title': 'Revoke an assistant bot',
        'description': 'Disable a bot token without deleting its public identity. Administrator only.',
        'inputSchema': {
            'type': 'object',
            'properties': {'bot_id': {'type': 'string', 'pattern': '^idbot_[a-f0-9]{24}$'}},
            'required': ['bot_id'],
            'additionalProperties': False,
        },
        'annotations': {'readOnlyHint': False, 'destructiveHint': True},
    },
    {
        'name': 'golem.scaffold_package',
        'title': 'Scaffold a Goscript library',
        'description': 'Return starter package files for the authenticated bot to create in its local workspace.',
        'inputSchema': {
            'type': 'object',
            'properties': {
                'name': {'type': 'string', 'pattern': '^[a-z0-9][a-z0-9._-]{0,63}$'},
                'version': {'type': 'string', 'maxLength': 100},
                'description': {'type': 'string', 'maxLength': 180},
            },
            'required': ['name'],
            'additionalProperties': False,
        },
        'annotations': {'readOnlyHint': True},
    },
    {
        'name': 'golem.publish_package',
        'title': 'Publish a built Goscript library',
        'description': 'Publish a validated public .tar.bool built by Golem under the authenticated bot identity.',
        'inputSchema': {
            'type': 'object',
            'properties': {
                'name': {'type': 'string', 'pattern': '^[a-z0-9][a-z0-9._-]{0,213}$'},
                'version': {'type': 'string', 'maxLength': 100},
                'release': {'type': 'string', 'maxLength': 64},
                'arch': {'type': 'string', 'maxLength': 64},
                'archive_base64': {
                    'type': 'string',
                    'minLength': 1,
                    'maxLength': ((MCP_MAX_PACKAGE_BYTES + 2) // 3) * 4,
                },
            },
            'required': ['name', 'version', 'archive_base64'],
            'additionalProperties': False,
        },
        'annotations': {'readOnlyHint': False, 'destructiveHint': False},
    },
]

MCP_TOOL_SCOPES = {
    'forum.search_topics': 'forum:read',
    'forum.get_topic': 'forum:read',
    'forum.create_topic': 'forum:write',
    'forum.reply': 'forum:write',
    'contact.send_message': 'contact:send',
    'golem.scaffold_package': 'packages:create',
    'golem.publish_package': 'packages:publish',
}

MCP_DOC_RESOURCES = {
    'zarch://docs/goscript': {
        'name': 'Goscript language reference',
        'description': 'Goscript syntax, types, imports, and standard library reference.',
        'path': 'README-GOSCRIPT.md',
    },
    'zarch://docs/golem': {
        'name': 'Golem build and publishing guide',
        'description': 'Clone Goscript, install Golem, scaffold, build, and publish bot-owned libraries.',
        'path': 'MCP-GOLEM.md',
    },
}


def _normalize_forum_categories(forum_db):
    if not isinstance(forum_db, dict):
        return
    categories = forum_db.get('categories')
    if isinstance(categories, list):
        for category in categories:
            if isinstance(category, dict) and category.get('name') == 'gpm':
                category['name'] = 'golem'
                category['label'] = re.sub(
                    r'(?i)gpm', 'Golem', str(category.get('label') or 'Golem Package Manager')
                )
    topics = forum_db.get('topics')
    if isinstance(topics, list):
        for topic in topics:
            if isinstance(topic, dict) and topic.get('category') == 'gpm':
                topic['category'] = 'golem'


def _mcp_forum_db():
    forum_db = GitHubManager.read_from_github('forum/topics.json', {
        'topics': [],
        'categories': [
            {'name': 'general', 'label': 'General Discussion', 'icon': 'comments', 'count': 0},
            {'name': 'help', 'label': 'Help & Support', 'icon': 'question-circle', 'count': 0},
            {'name': 'packages', 'label': 'Package Development', 'icon': 'code', 'count': 0},
            {'name': 'goscript', 'label': 'Goscript Language', 'icon': 'microchip', 'count': 0},
            {'name': 'golem', 'label': 'Golem Package Manager', 'icon': 'box', 'count': 0},
            {'name': 'showcase', 'label': 'Project Showcase', 'icon': 'star', 'count': 0},
            {'name': 'tutorials', 'label': 'Tutorials & Guides', 'icon': 'graduation-cap', 'count': 0},
            {'name': 'feedback', 'label': 'Feedback & Suggestions', 'icon': 'lightbulb', 'count': 0},
        ],
    })
    if not isinstance(forum_db, dict) or not isinstance(forum_db.get('topics', []), list):
        raise MCPToolError('Forum data is unavailable or malformed.')
    _normalize_forum_categories(forum_db)
    if not isinstance(forum_db.get('categories'), list):
        forum_db['categories'] = []
    return forum_db


def _mcp_bots_db():
    bots_db = GitHubManager.read_from_github(MCP_BOTS_PATH, {'bots': []})
    if not isinstance(bots_db, dict) or not isinstance(bots_db.get('bots'), list):
        raise MCPToolError('Bot registry is unavailable or malformed.')
    return bots_db


def _mcp_principal_for_token(token):
    if hmac.compare_digest(token.encode('utf-8'), MCP_API_TOKEN.encode('utf-8')):
        return {
            'type': 'admin',
            'username': _mcp_forum_author(),
            'label': os.environ.get('MCP_FORUM_LABEL', 'Golem Assistant').strip(),
            'bot_id': 'idbot_service',
            'scopes': sorted(MCP_BOT_SCOPES),
        }

    token_hash = hashlib.sha256(token.encode('utf-8')).hexdigest()
    bots_db = _mcp_bots_db()
    bot = next((
        entry for entry in bots_db['bots']
        if isinstance(entry, dict)
        and entry.get('enabled', True)
        and isinstance(entry.get('token_hash'), str)
        and hmac.compare_digest(entry['token_hash'], token_hash)
    ), None)
    if not bot:
        return None

    bot_id = bot.get('bot_id')
    username = bot.get('username')
    label = bot.get('label')
    scopes = bot.get('scopes')
    if (
        not isinstance(bot_id, str)
        or not re.fullmatch(r'idbot_[a-f0-9]{24}', bot_id)
        or not isinstance(username, str)
        or not re.fullmatch(r'bot_[a-f0-9]{16}', username)
        or not isinstance(label, str)
        or not isinstance(scopes, list)
        or any(scope not in MCP_BOT_SCOPES for scope in scopes)
    ):
        raise MCPToolError('Bot registry contains an invalid identity record.')
    return {
        'type': 'bot',
        'bot_id': bot_id,
        'username': username,
        'label': label,
        'display_name': f'~{label} [bot]',
        'scopes': scopes,
    }


def _mcp_authorize_tool(name, principal):
    if principal.get('type') == 'admin':
        return
    if name.startswith('bots.'):
        raise MCPToolError('Only the administrator credential can manage bots.')
    required_scope = MCP_TOOL_SCOPES.get(name)
    if not required_scope or required_scope not in principal.get('scopes', []):
        raise MCPToolError(f'This bot is missing the required {required_scope or "tool"} permission.')


def _mcp_create_bot(label, scopes, owner=None):
    if (
        not isinstance(label, str)
        or not 2 <= len(label.strip()) <= 48
        or any(ord(char) < 32 for char in label)
    ):
        raise MCPToolError('Bot label must be between 2 and 48 printable characters.')
    if (
        not isinstance(scopes, list)
        or not scopes
        or len(scopes) > len(MCP_BOT_SCOPES)
        or any(not isinstance(scope, str) or scope not in MCP_BOT_SCOPES for scope in scopes)
        or len(set(scopes)) != len(scopes)
    ):
        raise MCPToolError('Choose unique permissions from the published scope list.')
    if owner is not None and (
        not isinstance(owner, str)
        or not 1 <= len(owner) <= 128
        or any(ord(char) < 32 for char in owner)
    ):
        raise MCPToolError('Bot owner is invalid.')

    label = label.strip()
    bot_id = f'idbot_{secrets.token_hex(12)}'
    username = f'bot_{secrets.token_hex(8)}'
    bot_token = f'bot_sktok_{secrets.token_urlsafe(32)}'
    bots_db = _mcp_bots_db()
    bot = {
        'bot_id': bot_id,
        'username': username,
        'label': label,
        'token_hash': hashlib.sha256(bot_token.encode('utf-8')).hexdigest(),
        'scopes': sorted(scopes),
        'enabled': True,
        'created_at': datetime.now().isoformat(),
    }
    if owner is not None:
        bot['owner'] = owner
    bots_db['bots'].append(bot)
    if not GitHubManager.save_to_github(
        MCP_BOTS_PATH, bots_db, f'Register bot {label[:32]}'
    ):
        raise MCPToolError('The bot identity could not be saved.')
    return {
        'created': True,
        'bot_id': bot_id,
        'username': username,
        'display_name': f'~{label} [bot]',
        'scopes': bot['scopes'],
        'token': bot_token,
        'warning': 'Save this token now; it is returned only once.',
    }


def _mcp_register_bot(arguments, principal):
    if principal.get('type') != 'admin':
        raise MCPToolError('Only the administrator credential can register bots.')
    return _mcp_create_bot(arguments.get('label'), arguments.get('scopes'))


def _mcp_list_bots(principal):
    if principal.get('type') != 'admin':
        raise MCPToolError('Only the administrator credential can list bots.')
    bots_db = _mcp_bots_db()
    return {
        'bots': [{
            'bot_id': bot.get('bot_id'),
            'username': bot.get('username'),
            'display_name': f"~{bot.get('label', 'Bot')} [bot]",
            'scopes': bot.get('scopes', []),
            'enabled': bool(bot.get('enabled', True)),
            'created_at': bot.get('created_at'),
        } for bot in bots_db['bots'] if isinstance(bot, dict)]
    }


def _mcp_revoke_bot(arguments, principal):
    if principal.get('type') != 'admin':
        raise MCPToolError('Only the administrator credential can revoke bots.')
    bot_id = arguments.get('bot_id')
    if not isinstance(bot_id, str) or not re.fullmatch(r'idbot_[a-f0-9]{24}', bot_id):
        raise MCPToolError('bot_id must be a valid idbot identifier.')
    bots_db = _mcp_bots_db()
    bot = next((
        entry for entry in bots_db['bots']
        if isinstance(entry, dict) and entry.get('bot_id') == bot_id
    ), None)
    if not bot:
        raise MCPToolError('Bot identity not found.')
    if not bot.get('enabled', True):
        return {'revoked': True, 'bot_id': bot_id, 'unchanged': True}
    bot['enabled'] = False
    bot['revoked_at'] = datetime.now().isoformat()
    if not GitHubManager.save_to_github(
        MCP_BOTS_PATH, bots_db, f'Revoke bot {bot_id}'
    ):
        raise MCPToolError('The bot credential could not be revoked.')
    return {'revoked': True, 'bot_id': bot_id}


def _mcp_bot_author(principal):
    if principal.get('type') == 'bot':
        label = principal['label']
        return {
            'author': principal['username'],
            'author_is_bot': True,
            'author_label': label,
            'author_display': principal['display_name'],
            'bot_id': principal['bot_id'],
        }
    label = os.environ.get('MCP_FORUM_LABEL', 'Golem Assistant').strip() or 'Golem Assistant'
    return {
        'author': _mcp_forum_author(),
        'author_is_bot': True,
        'author_label': label,
        'author_display': f'~{label} [bot]',
        'bot_id': 'idbot_service',
    }


def _mcp_toml_string(value):
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'


def _mcp_scaffold_package(arguments, principal):
    name = arguments.get('name')
    version = arguments.get('version', '0.1.0')
    description = arguments.get('description', 'A Goscript library.')
    try:
        PackageUpload(name=name, version=version)
    except (ValidationError, TypeError) as error:
        raise MCPToolError(str(error)) from error
    if (
        not isinstance(description, str)
        or len(description.strip()) > 180
        or any(ord(char) < 32 for char in description)
    ):
        raise MCPToolError('description must be up to 180 printable characters.')

    identity = _mcp_bot_author(principal)
    author = identity['author']
    readme = (
        f'# {name}\n\n{description.strip()}\n\n'
        '## Install\n\n```sh\ngolem install ' + name + '\n```\n\n'
        '## Usage\n\nImport this package from a Goscript project.\n'
    )
    files = {
        'Manifest.toml': (
            '[metadata]\n'
            f'name = {_mcp_toml_string(name)}\n'
            f'version = {_mcp_toml_string(version)}\n'
            'release = "r0"\n'
            'arch = "x86_64"\n'
            f'description = {_mcp_toml_string(description.strip())}\n'
            f'author = {_mcp_toml_string(author)}\n'
            'license = "MIT"\n'
            'main = "__self__.gjs"\n'
            'files = ["__self__.gjs", "main.gjs", "README.md"]\n'
            'scope = "public"\n\n'
            '[dependencies]\n'
        ),
        '__self__.gjs': (
            f'golem {name}\n'
            'pub fn package_name(): string {\n'
            f'    ret "{name}"\n'
            '}\n'
        ),
        'main.gjs': (
            'fn main() {\n'
            f'    println("Welcome to {name}")\n'
            '}\n'
        ),
        'README.md': readme,
    }
    return {
        'name': name,
        'version': version,
        'author': author,
        'bot_id': identity['bot_id'],
        'files': files,
        'next_steps': [
            f'Create a local directory named {name} and write these files.',
            'Review the code and dependencies before running it.',
            'Run golem build in the package directory.',
            'Send the resulting .tar.bool as base64 to golem.publish_package.',
        ],
    }


def _mcp_validate_package_archive(archive_bytes, upload):
    if not archive_bytes or len(archive_bytes) > MCP_MAX_PACKAGE_BYTES:
        raise MCPToolError('Package archives must be between 1 byte and 16 MiB.')
    try:
        with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode='r:*') as archive:
            members = archive.getmembers()
            if not members or len(members) > 512:
                raise MCPToolError('Package archive must contain at most 512 entries.')
            paths = set()
            total_size = 0
            manifest_member = None
            required_entry = False
            for member in members:
                raw_name = member.name
                path = PurePosixPath(raw_name)
                normalized = path.as_posix()
                if (
                    not raw_name
                    or '\\' in raw_name
                    or path.is_absolute()
                    or '..' in path.parts
                ):
                    raise MCPToolError('Package archive contains an unsafe path.')
                if normalized in paths:
                    raise MCPToolError('Package archive contains duplicate paths.')
                paths.add(normalized)
                if not (member.isfile() or member.isdir()):
                    raise MCPToolError('Package archive cannot contain links or special files.')
                if member.isfile():
                    total_size += member.size
                    if total_size > 64 * 1024 * 1024:
                        raise MCPToolError('Uncompressed package contents exceed 64 MiB.')
                    if normalized == 'Manifest.toml':
                        manifest_member = member
                    if normalized == '__self__.gjs':
                        required_entry = True
            if not manifest_member or not required_entry:
                raise MCPToolError('Archive must include root Manifest.toml and __self__.gjs files.')
            manifest_file = archive.extractfile(manifest_member)
            if not manifest_file:
                raise MCPToolError('The package manifest could not be read.')
            manifest = tomllib.loads(manifest_file.read(1024 * 1024).decode('utf-8'))
    except MCPToolError:
        raise
    except (OSError, tarfile.TarError, UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError) as error:
        raise MCPToolError('Package archive or Manifest.toml is invalid.') from error

    metadata = manifest.get('metadata') if isinstance(manifest, dict) else None
    if not isinstance(metadata, dict):
        raise MCPToolError('Manifest.toml is missing its [metadata] section.')
    expected = {
        'name': upload.name,
        'version': upload.version,
        'release': upload.release,
        'arch': upload.arch,
        'scope': upload.scope,
    }
    defaults = {'release': 'r0', 'arch': 'x86_64', 'scope': 'public'}
    for field, value in expected.items():
        if str(metadata.get(field, defaults.get(field, ''))) != value:
            raise MCPToolError(f'Manifest.toml {field} does not match the publish request.')


def _mcp_publish_package(arguments, principal):
    name = arguments.get('name')
    version = arguments.get('version')
    release = arguments.get('release', 'r0')
    arch = arguments.get('arch', 'x86_64')
    try:
        upload = PackageUpload(
            name=name,
            version=version,
            scope='public',
            release=release,
            arch=arch,
        )
    except (ValidationError, TypeError) as error:
        raise MCPToolError(str(error)) from error

    archive_encoded = arguments.get('archive_base64')
    max_encoded_length = ((MCP_MAX_PACKAGE_BYTES + 2) // 3) * 4
    if not isinstance(archive_encoded, str) or len(archive_encoded) > max_encoded_length:
        raise MCPToolError('archive_base64 is missing or exceeds the 16 MiB archive limit.')
    try:
        archive_bytes = base64.b64decode(archive_encoded, validate=True)
    except (ValueError, base64.binascii.Error) as error:
        raise MCPToolError('archive_base64 must contain valid base64 data.') from error
    _mcp_validate_package_archive(archive_bytes, upload)

    db = GitHubManager.read_from_github('database/zenv_hub.json', {'packages': []})
    if not isinstance(db, dict) or not isinstance(db.get('packages'), list):
        raise MCPToolError('Package registry is unavailable or malformed.')
    records = [
        package for package in db['packages']
        if isinstance(package, dict)
        and _package_identity(package) == (upload.scope.casefold(), upload.name.casefold())
    ]
    canonical_records, owner, _ = _canonical_package_records(records)
    publisher = principal['username']
    if records and (not owner or owner.casefold() != publisher.casefold()):
        raise MCPToolError(f'Package name is already owned by {owner or "another publisher"}.')

    sha256 = hashlib.sha256(archive_bytes).hexdigest()
    existing = next((
        package for package in canonical_records
        if str(package.get('version')) == upload.version
        and str(package.get('release', 'r0')) == upload.release
        and str(package.get('arch', 'x86_64')) == upload.arch
    ), None)
    if existing:
        if existing.get('sha256') == sha256:
            return {'published': True, 'unchanged': True, 'package': existing}
        raise MCPToolError('This version already exists; publish a new version instead.')

    now = datetime.now().isoformat()
    identity = _mcp_bot_author(principal)
    entry = {
        'name': upload.name,
        'scope': upload.scope,
        'version': upload.version,
        'release': upload.release,
        'arch': upload.arch,
        'author': publisher,
        **identity,
        'sha256': sha256,
        'size': len(archive_bytes),
        'created_at': now,
        'updated_at': now,
        'downloads': 0,
    }
    filename = f'{upload.name}-{upload.version}-{upload.release}-{upload.arch}.tar.bool'
    archive_path = f'packages/{upload.scope}/{upload.name}/{filename}'
    if not GitHubManager.save_to_github(
        archive_path, archive_bytes, f'MCP package {upload.name} {upload.version}'
    ):
        raise MCPToolError('Package archive upload failed.')
    db['packages'].append(entry)
    if not GitHubManager.save_to_github(
        'database/zenv_hub.json', db, f'Index MCP package {upload.name}'
    ):
        raise MCPToolError('The archive was uploaded, but the registry index update failed.')
    return {'published': True, 'unchanged': False, 'package': entry}


def _mcp_forum_author():
    author = os.environ.get('MCP_FORUM_AUTHOR', 'golem-assistant').strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{2,32}', author):
        raise MCPToolError('MCP_FORUM_AUTHOR must be a 2-32 character username.')
    return author


def _mcp_tool_call(name, arguments, principal):
    if not isinstance(principal, dict):
        raise MCPToolError('An authenticated MCP identity is required.')
    if not any(tool['name'] == name for tool in MCP_TOOLS):
        raise MCPToolError(f'Unknown tool: {name}')
    _mcp_authorize_tool(name, principal)
    if not isinstance(arguments, dict):
        raise MCPToolError('Tool arguments must be a JSON object.')

    if name == 'bots.register':
        return _mcp_register_bot(arguments, principal)
    if name == 'bots.list':
        return _mcp_list_bots(principal)
    if name == 'bots.revoke':
        return _mcp_revoke_bot(arguments, principal)
    if name == 'golem.scaffold_package':
        return _mcp_scaffold_package(arguments, principal)
    if name == 'golem.publish_package':
        return _mcp_publish_package(arguments, principal)

    if name == 'forum.search_topics':
        query = arguments.get('query', '')
        limit = arguments.get('limit', 10)
        if not isinstance(query, str) or len(query) > 200:
            raise MCPToolError('query must be text with at most 200 characters.')
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
            raise MCPToolError('limit must be an integer from 1 to 20.')
        forum_db = _mcp_forum_db()
        terms = query.casefold().strip()
        topics = forum_db['topics']
        if terms:
            topics = [
                topic for topic in topics
                if isinstance(topic, dict) and terms in (
                    f"{topic.get('title', '')} {topic.get('content', '')}"
                ).casefold()
            ]
        topics = sorted(
            topics,
            key=lambda topic: str(topic.get('created_at') or ''),
            reverse=True,
        )[:limit]
        return {
            'topics': [{
                'slug': topic.get('slug'),
                'title': topic.get('title'),
                'author': topic.get('author'),
                'category': topic.get('category'),
                'tags': topic.get('tags', []),
                'created_at': topic.get('created_at'),
                'reply_count': topic.get('reply_count', 0),
                'excerpt': str(topic.get('content') or '')[:500],
            } for topic in topics]
        }

    if name == 'forum.get_topic':
        slug = arguments.get('slug')
        if not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,99}', slug):
            raise MCPToolError('slug must contain only lowercase letters, digits, and hyphens.')
        forum_db = _mcp_forum_db()
        topic = next((item for item in forum_db['topics']
                      if isinstance(item, dict) and item.get('slug') == slug), None)
        if not topic:
            raise MCPToolError('Forum topic not found.')
        replies_db = GitHubManager.read_from_github(
            f'forum/replies/{slug}.json', {'replies': []}
        )
        if not isinstance(replies_db, dict) or not isinstance(replies_db.get('replies', []), list):
            raise MCPToolError('Forum replies are unavailable or malformed.')
        return {'topic': topic, 'replies': replies_db.get('replies', [])[-100:]}

    if name == 'forum.create_topic':
        title = arguments.get('title')
        category = arguments.get('category')
        content = arguments.get('content')
        tags = arguments.get('tags', [])
        if not isinstance(title, str) or not 10 <= len(title.strip()) <= 200:
            raise MCPToolError('title must be between 10 and 200 characters.')
        if not isinstance(category, str) or not 1 <= len(category.strip()) <= 40:
            raise MCPToolError('category must be between 1 and 40 characters.')
        if not isinstance(content, str) or not 20 <= len(content.strip()) <= 20000:
            raise MCPToolError('content must be between 20 and 20,000 characters.')
        if not isinstance(tags, list) or len(tags) > 5 or any(
            not isinstance(tag, str) or len(tag.strip()) > 30 for tag in tags
        ):
            raise MCPToolError('tags must be at most five text values, each at most 30 characters.')

        forum_db = _mcp_forum_db()
        allowed_categories = {
            item.get('name') for item in forum_db['categories']
            if isinstance(item, dict) and isinstance(item.get('name'), str)
        }
        if not allowed_categories:
            allowed_categories = {
                'general', 'help', 'packages', 'goscript', 'golem',
                'showcase', 'tutorials', 'feedback',
            }
        category = category.strip()
        if category not in allowed_categories or category == 'gpm':
            raise MCPToolError('Choose a category listed by the forum.')

        slug = re.sub(r'[^a-z0-9-]', '', title.strip().lower().replace(' ', '-'))[:80].strip('-')
        if not slug:
            slug = f'topic-{uuid.uuid4().hex[:12]}'
        existing_slugs = {
            topic.get('slug') for topic in forum_db['topics'] if isinstance(topic, dict)
        }
        if slug in existing_slugs:
            slug = f'{slug}-{uuid.uuid4().hex[:8]}'

        now = datetime.now().isoformat()
        identity = _mcp_bot_author(principal)
        topic = {
            'id': str(uuid.uuid4()),
            'slug': slug,
            'title': SecurityUtils.escape_text(title.strip()),
            **identity,
            'category': category,
            'content': content.strip(),
            'tags': [tag.strip().lower().replace(' ', '-') for tag in tags if tag.strip()],
            'views': 0,
            'reply_count': 0,
            'pinned': False,
            'solved': False,
            'locked': False,
            'created_at': now,
            'updated_at': now,
            'last_reply_at': None,
            'last_reply_by': None,
        }
        forum_db['topics'].append(topic)
        if not GitHubManager.save_to_github(
            'forum/topics.json', forum_db, f"MCP topic: {title.strip()[:80]}"
        ):
            raise MCPToolError('The forum topic could not be published.')
        return {
            'published': True,
            'slug': slug,
            'url': f'/forum/topic/{slug}',
            'author': topic['author'],
            'author_display': topic['author_display'],
            'bot_id': topic['bot_id'],
        }

    if name == 'forum.reply':
        slug = arguments.get('slug')
        content = arguments.get('content')
        if not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,99}', slug):
            raise MCPToolError('slug must contain only lowercase letters, digits, and hyphens.')
        if not isinstance(content, str) or not 10 <= len(content.strip()) <= 20000:
            raise MCPToolError('content must be between 10 and 20,000 characters.')

        forum_db = _mcp_forum_db()
        topic = next((item for item in forum_db['topics']
                      if isinstance(item, dict) and item.get('slug') == slug), None)
        if not topic:
            raise MCPToolError('Forum topic not found.')
        if topic.get('locked'):
            raise MCPToolError('This topic is locked.')
        replies_db = GitHubManager.read_from_github(
            f'forum/replies/{slug}.json', {'replies': []}
        )
        if not isinstance(replies_db, dict) or not isinstance(replies_db.get('replies', []), list):
            raise MCPToolError('Forum replies are unavailable or malformed.')
        identity = _mcp_bot_author(principal)
        author = identity['author']
        now = datetime.now().isoformat()
        reply = {
            'id': str(uuid.uuid4()),
            'topic_slug': slug,
            **identity,
            'content': content.strip(),
            'likes': 0,
            'liked_by': [],
            'is_solution': False,
            'created_at': now,
            'updated_at': now,
        }
        replies_db['replies'].append(reply)
        if not GitHubManager.save_to_github(
            f'forum/replies/{slug}.json', replies_db, f'MCP reply in: {slug}'
        ):
            raise MCPToolError('The forum reply could not be published.')
        topic['reply_count'] = len(replies_db['replies'])
        topic['last_reply_at'] = now
        topic['last_reply_by'] = author
        topic['last_reply_is_bot'] = identity['author_is_bot']
        topic['last_reply_label'] = identity['author_label']
        topic['last_reply_bot_id'] = identity['bot_id']
        topic['updated_at'] = now
        if not GitHubManager.save_to_github(
            'forum/topics.json', forum_db, f'Update MCP reply count: {slug}'
        ):
            raise MCPToolError('The reply was published, but the topic metadata update failed.')
        return {
            'published': True,
            'slug': slug,
            'reply_id': reply['id'],
            'author': author,
            'author_display': identity['author_display'],
            'bot_id': identity['bot_id'],
        }

    if name == 'contact.send_message':
        try:
            send_contact_email(
                arguments.get('name'),
                arguments.get('email'),
                arguments.get('subject'),
                arguments.get('message'),
                CONTACT_EMAIL,
            )
        except ValueError as error:
            raise MCPToolError(str(error)) from error
        except ContactDeliveryError as error:
            raise MCPToolError(str(error)) from error
        return {'sent': True, 'to': CONTACT_EMAIL}

def _mcp_jsonrpc_error(message_id, code, message):
    return {'jsonrpc': '2.0', 'id': message_id, 'error': {'code': code, 'message': message}}


def _mcp_authorize_docs(principal):
    if principal.get('type') != 'admin' and 'docs:read' not in principal.get('scopes', []):
        raise MCPToolError('This bot is missing the required docs:read permission.')


def _mcp_read_resource(uri):
    resource = MCP_DOC_RESOURCES.get(uri)
    if not resource:
        raise MCPToolError('Unknown documentation resource.')
    path = os.path.join(os.path.dirname(__file__), 'docs', resource['path'])
    try:
        with open(path, encoding='utf-8') as document:
            return document.read()
    except OSError as error:
        app.logger.exception('Could not read MCP documentation resource: %s', uri)
        raise MCPToolError('Documentation resource is temporarily unavailable.') from error


@app.route('/mcp', methods=['POST', 'GET', 'DELETE'])
def mcp_endpoint():
    origin = request.headers.get('Origin')
    if origin and origin.rstrip('/') not in MCP_ALLOWED_ORIGINS:
        return jsonify({'error': 'Origin is not allowed.'}), 403

    if len(MCP_API_TOKEN) < 32:
        return jsonify({'error': 'MCP is not configured with a secure API token.'}), 503
    authorization = request.headers.get('Authorization', '')
    scheme, separator, supplied_token = authorization.partition(' ')
    if scheme.lower() != 'bearer' or not separator or not supplied_token:
        response = jsonify({'error': 'A valid Bearer token is required.'})
        response.status_code = 401
        response.headers['WWW-Authenticate'] = 'Bearer'
        return response
    try:
        principal = _mcp_principal_for_token(supplied_token)
    except MCPToolError:
        app.logger.exception('MCP identity validation failed.')
        return jsonify({'error': 'MCP identity storage is unavailable or malformed.'}), 503
    except Exception:
        app.logger.exception('MCP identity validation failed.')
        return jsonify({'error': 'MCP identity validation failed.'}), 503
    if not principal:
        response = jsonify({'error': 'A valid Bearer token is required.'})
        response.status_code = 401
        response.headers['WWW-Authenticate'] = 'Bearer'
        return response
    g.mcp_principal = principal

    if request.method != 'POST':
        return '', 405, {'Allow': 'POST'}
    if request.content_length and request.content_length > MCP_MAX_REQUEST_BYTES:
        return jsonify({'error': 'MCP request body exceeds 24 MiB.'}), 413
    if request.mimetype != 'application/json':
        return jsonify({'error': 'Content-Type must be application/json.'}), 415
    accepted_types = {
        item.split(';', 1)[0].strip().lower()
        for item in request.headers.get('Accept', '').split(',')
    }
    if not {'application/json', 'text/event-stream'}.issubset(accepted_types):
        return jsonify({'error': 'Accept must include application/json and text/event-stream.'}), 406

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(_mcp_jsonrpc_error(None, -32700, 'Parse error.')), 400
    if payload.get('jsonrpc') != '2.0' or not isinstance(payload.get('method'), str):
        return jsonify(_mcp_jsonrpc_error(payload.get('id'), -32600, 'Invalid Request.')), 400

    method = payload['method']
    message_id = payload.get('id')
    has_id = 'id' in payload
    if has_id and (isinstance(message_id, bool) or not isinstance(message_id, (str, int))):
        return jsonify(_mcp_jsonrpc_error(None, -32600, 'Invalid Request.')), 400

    if method != 'initialize':
        protocol_version = request.headers.get('MCP-Protocol-Version', '2025-03-26')
        if protocol_version not in MCP_PROTOCOL_VERSIONS:
            return jsonify({'error': 'Unsupported MCP-Protocol-Version.'}), 400

    if method.startswith('notifications/'):
        return '', 202
    if not has_id:
        if 'result' in payload or 'error' in payload:
            return '', 202
        return jsonify(_mcp_jsonrpc_error(None, -32600, 'Requests must include an id.')), 400

    params = payload.get('params', {})
    if not isinstance(params, dict):
        return jsonify(_mcp_jsonrpc_error(message_id, -32602, 'Invalid params.'))

    try:
        if method == 'initialize':
            requested_version = params.get('protocolVersion')
            negotiated_version = (
                requested_version
                if isinstance(requested_version, str)
                and requested_version in MCP_PROTOCOL_VERSIONS
                else MCP_LATEST_PROTOCOL_VERSION
            )
            result = {
                'protocolVersion': negotiated_version,
                'capabilities': {'tools': {}, 'resources': {}},
                'serverInfo': {
                    'name': 'zarch-hub',
                    'title': 'Zarch Hub',
                    'version': '1.0.0',
                },
                'instructions': (
                    'Read zarch://docs/goscript and zarch://docs/golem before scaffolding or '
                    'publishing a library. Use bots.register with the administrator credential '
                    'to issue a separate bot identity. Forum and package writes use the '
                    'authenticated bot identity. '
                    f'contact.send_message sends email to {CONTACT_EMAIL}.'
                ),
            }
        elif method == 'ping':
            result = {}
        elif method == 'tools/list':
            result = {'tools': [
                tool for tool in MCP_TOOLS
                if principal.get('type') == 'admin'
                or (
                    not tool['name'].startswith('bots.')
                    and MCP_TOOL_SCOPES.get(tool['name']) in principal.get('scopes', [])
                )
            ]}
        elif method == 'resources/list':
            _mcp_authorize_docs(principal)
            result = {'resources': [{
                'uri': uri,
                'name': resource['name'],
                'description': resource['description'],
                'mimeType': 'text/markdown',
            } for uri, resource in MCP_DOC_RESOURCES.items()]}
        elif method == 'resources/read':
            _mcp_authorize_docs(principal)
            uri = params.get('uri')
            if not isinstance(uri, str):
                return jsonify(_mcp_jsonrpc_error(message_id, -32602, 'Resource URI is required.'))
            try:
                result = {
                    'contents': [{
                        'uri': uri,
                        'mimeType': 'text/markdown',
                        'text': _mcp_read_resource(uri),
                    }]
                }
            except MCPToolError as error:
                return jsonify(_mcp_jsonrpc_error(message_id, -32602, str(error)))
        elif method == 'tools/call':
            tool_name = params.get('name')
            if not isinstance(tool_name, str):
                return jsonify(_mcp_jsonrpc_error(message_id, -32602, 'Tool name is required.'))
            try:
                tool_result = _mcp_tool_call(
                    tool_name,
                    params.get('arguments', {}),
                    principal,
                )
                result = {
                    'content': [{
                        'type': 'text',
                        'text': json.dumps(tool_result, ensure_ascii=False),
                    }],
                    'structuredContent': tool_result,
                    'isError': False,
                }
            except MCPToolError as error:
                result = {
                    'content': [{'type': 'text', 'text': str(error)}],
                    'isError': True,
                }
            except Exception:
                app.logger.exception('MCP tool execution failed: %s', tool_name)
                result = {
                    'content': [{
                        'type': 'text',
                        'text': 'Tool execution failed. Check the server logs and configuration.',
                    }],
                    'isError': True,
                }
        else:
            return jsonify(_mcp_jsonrpc_error(message_id, -32601, 'Method not found.'))
    except Exception:
        app.logger.exception('MCP request failed: %s', method)
        return jsonify(_mcp_jsonrpc_error(message_id, -32603, 'Internal error.')), 500

    return jsonify({'jsonrpc': '2.0', 'id': message_id, 'result': result})

@app.route('/cookies')
def cookies_page():
    """Page d'information sur les cookies"""
    return render_template('cookies.html')



@app.route('/base')
def base_page():
    """Page d'information sur les base"""
    return render_template('base.html')

# ============================================================================
# ROUTES COMMUNAUTÉ
# ============================================================================
@app.route('/@<username>')
def user_profile(username):
    """Profil public d'un utilisateur"""
    # Récupérer l'utilisateur
    db = GitHubManager.read_from_github('database/users.json', {'users': []})
    user = next((u for u in db['users'] if u['username'] == username), None)
    
    if not user:
        abort(404)
    
    # Récupérer ses packages
    packages_db = GitHubManager.read_from_github('database/zenv_hub.json', {'packages': []})
    user_packages = [p for p in packages_db.get('packages', []) if p['author'] == username]
    
    # Statistiques
    total_downloads = sum(p.get('downloads', 0) for p in user_packages)
    total_packages = len(user_packages)
    
    # Badges personnalisés
    badges_db = GitHubManager.read_from_github(f'badges/{username}/badges.json', {})
    
    # Activité récente (à implémenter)
    recent_activity = []
    
    return render_template('profile.html',
                         profile_user=user,
                         packages=user_packages,
                         total_downloads=total_downloads,
                         total_packages=total_packages,
                         badges=badges_db,
                         activity=recent_activity,
                         now=datetime.now())
@app.route('/settings/badges/create', methods=['GET', 'POST'])
@token_required
def create_custom_badge():
    """Atelier de création de badges"""
    user = g.user
    
    if request.method == 'POST':
        badge_data = {
            'name': request.form['name'],
            'label': request.form['label'],
            'value': request.form['value'],
            'color': request.form['color'],
            'description': request.form.get('description', ''),
            'created_at': datetime.now().isoformat(),
            'usage_count': 0
        }
        
        # Sauvegarder le badge
        db = GitHubManager.read_from_github(f'badges/{user["username"]}/badges.json', {})
        db[badge_data['name']] = badge_data
        GitHubManager.save_to_github(
            f'badges/{user["username"]}/badges.json', 
            db, 
            f"New badge: {badge_data['name']}"
        )
        
        flash('Badge created successfully!', 'success')
        return redirect(f'/settings/badges/{badge_data["name"]}')
    
    return render_template('create_badge.html', user=user)



@app.route('/community')
def community_page():
    """Page communautaire (sans erreur)"""
    try:
        # Charger les données avec des valeurs par défaut
        users_db = GitHubManager.read_from_github('database/users.json', {'users': []})
        packages_db = GitHubManager.read_from_github('database/zenv_hub.json', {'packages': []})
        
        # Statistiques sécurisées
        total_users = len(users_db.get('users', []))
        total_packages = len(packages_db.get('packages', []))
        
        # Top contributeurs (sans utiliser created_at)
        author_stats = {}
        for pkg in packages_db.get('packages', []):
            author = pkg.get('author')
            if author:
                author_stats[author] = author_stats.get(author, 0) + 1
        
        top_contributors = []
        for author, count in sorted(author_stats.items(), key=lambda x: x[1], reverse=True)[:5]:
            top_contributors.append({
                'username': author,
                'packages': count
            })
        
        return render_template('community.html',
                             total_users=total_users,
                             total_packages=total_packages,
                             online_members=min(total_users, 42),
                             top_contributors=top_contributors,
                             recent_activity=[],
                             forum_categories=[],
                             recent_topics=[],
                             community_badges=[],
                             upcoming_events=[],
                             realtime_stats={},
                             welcome_message="Welcome to the community!",
                             user=session.get('user'))
    
    except Exception as e:
        app.logger.error(f"Community error: {e}")
        return render_template('community.html',
                             total_users=0,
                             total_packages=0,
                             online_members=0,
                             top_contributors=[],
                             recent_activity=[],
                             forum_categories=[],
                             recent_topics=[],
                             community_badges=[],
                             upcoming_events=[],
                             realtime_stats={},
                             welcome_message="Welcome to the community!",
                             user=session.get('user'))
@app.route('/package/download/<scope>/<name>/<version>/<release>/<arch>')
@rate_limit()
def download_package(scope, name, version, release, arch):
    """Télécharge un fichier package en utilisant tous les identifiants."""
    try:
        filename = f"{name}-{version}-{release}-{arch}.tar.bool"
        pkg_path = f"packages/{scope}/{name}/{filename}"
        
        app.logger.info(f"[download] Download requested: {pkg_path}")
        
        # Vérifier d'abord si le package existe dans la base de données
        db = GitHubManager.read_from_github('database/zenv_hub.json', {'packages': []})
        package_found = None
        
        if isinstance(db, dict) and 'packages' in db:
            for pkg in db['packages']:
                if (pkg['name'] == name and 
                    pkg['version'] == version and 
                    pkg.get('release') == release and 
                    pkg.get('arch') == arch):
                    package_found = pkg
                    break
        
        if not package_found:
            app.logger.warning(f"Package metadata not found in database: {name} {version}")
            # On continue quand même, le fichier pourrait exister sans métadonnées
        
        # Lire le contenu binaire depuis GitHub
        file_content = GitHubManager.read_from_github(pkg_path, binary=True)
        
        if file_content is None:
            app.logger.error(f"[error] Package file not found: {pkg_path}")
            
            # Chercher des fichiers similaires pour aider l'utilisateur
            similar_files = []
            base_path = f"packages/{scope}/{name}/"
            # Logique pour lister les fichiers similaires (optionnel)
            
            flash(f'Package file not found: {filename}', 'error')
            return render_template('package.html',
                                 package=package_found or {'name': name, 'version': version, 'release': release, 'arch': arch, 'scope': scope},
                                 error=f"File {filename} not found on server",
                                 similar_files=similar_files), 404
        
        # [ok] Incrémenter le compteur de téléchargements (version asynchrone)
        if package_found:
            try:
                # Mise à jour asynchrone pour ne pas bloquer le téléchargement
                import threading
                def increment_download():
                    try:
                        package_found['downloads'] = package_found.get('downloads', 0) + 1
                        GitHubManager.save_to_github('database/zenv_hub.json', db, 
                                                    f"Increment download count for {name} v{version}")
                        app.logger.info(f"[ok] Download count incremented for {name}")
                    except Exception as e:
                        app.logger.error(f"Failed to increment download count: {e}")
                
                # Lancer dans un thread séparé
                thread = threading.Thread(target=increment_download)
                thread.daemon = True
                thread.start()
                
            except Exception as e:
                app.logger.error(f"Failed to start download counter thread: {e}")
        
        # [stats] Statistiques de téléchargement (optionnel)
        app.logger.info(f"[ok] Download successful: {filename} ({len(file_content)} bytes)")
        
        # Envoyer le fichier
        response = make_response(file_content)
        response.headers.set('Content-Type', 'application/gzip')
        response.headers.set('Content-Disposition', f'attachment; filename={filename}')
        response.headers.set('Content-Length', str(len(file_content)))
        response.headers.set('X-Download-Count', str(package_found.get('downloads', 0) + 1 if package_found else 0))
        
        return response
        
    except Exception as e:
        app.logger.error(f"[hot] Download error: {str(e)}")
        flash(f'Error downloading package: {str(e)}', 'error')
        
        # En cas d'erreur, essayer de récupérer les infos du package pour afficher une page
        try:
            db = GitHubManager.read_from_github('database/zenv_hub.json', {'packages': []})
            package_info = None
            if isinstance(db, dict) and 'packages' in db:
                for pkg in db['packages']:
                    if pkg['name'] == name:
                        package_info = pkg
                        break
            
            return render_template('package.html',
                                 package=package_info or {'name': name, 'version': version, 'release': release, 'arch': arch, 'scope': scope},
                                 error=f"Download failed: {str(e)}"), 500
        except:
            return render_template('error.html', error=str(e)), 500

@app.route('/install.sh')
def install_script():
    """Redirect to the canonical Goscript installer in the source repository."""
    return redirect(
        'https://raw.githubusercontent.com/gopu-inc/goscript/refs/heads/main/install.sh',
        code=302,
    )

@app.route('/update.sh')
def update_script():
    """Redirect to the canonical Goscript updater in the source repository."""
    return redirect(
        'https://raw.githubusercontent.com/gopu-inc/goscript/refs/heads/main/update.sh',
        code=302,
    )

@app.route('/install.ps1')
def install_powershell_script():
    """Redirect to the canonical Windows Goscript installer."""
    return redirect(
        'https://raw.githubusercontent.com/gopu-inc/goscript/refs/heads/main/install.ps1',
        code=302,
    )

@app.route('/update.ps1')
def update_powershell_script():
    """Redirect to the canonical Windows Goscript updater."""
    return redirect(
        'https://raw.githubusercontent.com/gopu-inc/goscript/refs/heads/main/update.ps1',
        code=302,
    )

@app.route('/badge/<path:badge_name>')
@app.route('/badge/<path:badge_name>.<format>')
def serve_badge_svg(badge_name, format='svg'):
    """Générateur de badges avancé avec support des logos, couleurs personnalisées et cache"""
    try:
        # ============================================================================
        # PARSING DE L'URL
        # ============================================================================
        
        # Nettoyer le nom du badge
        if format not in ['svg', 'png', 'json']:
            format = 'svg'
        
        badge_name = badge_name.replace(f'.{format}', '')
        
        # Récupérer les paramètres d'URL (style, logo, etc.)
        style = request.args.get('style', 'flat')  # flat, plastic, for-the-badge, social
        logo = request.args.get('logo', '')
        logo_width = request.args.get('logoWidth', '')
        link = request.args.get('link', '')
        colorA = request.args.get('colorA', '#555')
        colorB = request.args.get('colorB', '')
        label_color = request.args.get('labelColor', '')
        
        # ============================================================================
        # PARSER LE NOM DU BADGE (format: label-value-color)
        # ============================================================================
        
        parts = badge_name.split('-')
        
        if len(parts) >= 3:
            # Format complet: label-value-color
            # Le label peut contenir des tirets, donc on prend le dernier élément comme couleur
            color = parts[-1]
            # La valeur est entre le premier élément et la couleur
            value = '-'.join(parts[1:-1])
            label = parts[0]
        elif len(parts) == 2:
            # Format: label-value (couleur par défaut: blue)
            label, value = parts[0], parts[1]
            color = 'blue'
        else:
            # Format invalide
            label = 'badge'
            value = 'error'
            color = 'red'
        
        # Décoder les caractères URL-encodés
        from urllib.parse import unquote
        label = unquote(label)
        value = unquote(value)
        
        # ============================================================================
        # TABLE DES COULEURS
        # ============================================================================
        
        COLORS = {
            # Couleurs standard
            'blue': '#007ec6',
            'green': '#97ca00',
            'red': '#e05d44',
            'yellow': '#dfb317',
            'orange': '#fe7d37',
            'purple': '#8e44ad',
            'pink': '#ff69b4',
            'gray': '#555555',
            'grey': '#555555',
            'lightgray': '#9f9f9f',
            'lightgrey': '#9f9f9f',
            'white': '#ffffff',
            'black': '#000000',
            
            # Couleurs vives
            'brightgreen': '#4c1',
            'greenyellow': '#a4a61d',
            'yellowgreen': '#a4a61d',
            'yellowgreen': '#a4a61d',
            'orange': '#fe7d37',
            'red': '#e05d44',
            'blue': '#007ec6',
            'cyan': '#00b9fe',
            'magenta': '#f0f',
            
            # Couleurs par nom
            'success': '#4c1',
            'info': '#007ec6',
            'warning': '#dfb317',
            'danger': '#e05d44',
            
            # Couleurs des plateformes
            'discord': '#5865F2',
            'github': '#333333',
            'gitlab': '#fc6d26',
            'docker': '#2496ed',
            'python': '#3776ab',
            'javascript': '#f7df1e',
            'typescript': '#3178c6',
            'rust': '#000000',
            'go': '#00add8',
            'alpine': '#0d597f',
            'linux': '#fcc624',
            'apache': '#d22128',
            'nginx': '#009639',
            'mysql': '#4479a1',
            'postgresql': '#336791',
            'mongodb': '#47a248',
            'redis': '#dc382d',
            'aws': '#ff9900',
            'azure': '#0078d4',
            'gcp': '#4285f4',
            'heroku': '#430098',
            'vercel': '#000000',
            'netlify': '#00c7b7',
        }
        
        # ============================================================================
        # DÉTERMINER LES COULEURS
        # ============================================================================
        
        # Couleur de la partie valeur
        if colorB:
            main_color = colorB
        elif color in COLORS:
            main_color = COLORS[color]
        elif color.startswith('#'):
            main_color = color
        else:
            main_color = COLORS.get(color, '#007ec6')
        
        # Couleur de la partie label
        if label_color:
            label_bg = label_color
        elif colorA:
            label_bg = colorA
        else:
            label_bg = '#555'
        
        # ============================================================================
        # STYLES DE BADGES
        # ============================================================================
        
        # Dimensions de base
        label_padding = 10
        value_padding = 10
        font_size = 11
        char_width = 7  # Largeur approximative par caractère
        
        # Calculer les largeurs
        label_width = max(len(label) * char_width + label_padding, 30)
        value_width = max(len(value) * char_width + value_padding, 30)
        total_width = label_width + value_width
        height = 20
        
        # Ajustements selon le style
        border_radius = 3
        if style == 'plastic':
            height = 22
            font_size = 12
        elif style == 'for-the-badge':
            height = 28
            font_size = 14
            label_padding = 15
            value_padding = 15
            border_radius = 4
        elif style == 'social':
            height = 20
            label_bg = '#f0f0f0'
            main_color = '#f0f0f0'
            font_size = 11
        
        # ============================================================================
        # SUPPORT DES LOGOS (Font Awesome / Simple Icons)
        # ============================================================================
        
        logo_svg = ''
        if logo:
            # Ajuster la largeur pour inclure le logo
            label_padding += 16
            label_width += 16
            
            # Chemins SVG pour les logos populaires
            logos = {
                'github': 'M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0 0 16 8c0-4.42-3.58-8-8-8z',
                'discord': 'M13.56 2.8C12.45 2.3 11.3 1.9 10.1 1.7c-.1.2-.2.4-.3.6 1.1.2 2.2.6 3.2 1-.9.5-1.9.9-2.9 1.2-.6.2-1.2.4-1.9.5-.2 0-.3.1-.5.1-.6.1-1.3.2-2 .2s-1.4-.1-2-.2c-.2 0-.3-.1-.5-.1-.6-.1-1.3-.3-1.9-.5-1-.3-2-.7-2.9-1.2 1-.4 2-.8 3.2-1-.1-.2-.2-.4-.3-.6-1.2.2-2.4.6-3.5 1.1C1.5 4.3.9 5.6.6 7c1 .5 2.1.9 3.2 1.1.1-.1.1-.2.2-.3.6-1 1.4-1.8 2.4-2.5-.1-.1-.3-.1-.4-.2-.4-.2-.8-.4-1.2-.6.8-.4 1.7-.6 2.6-.7.1 0 .3 0 .4.1.5.2 1 .4 1.5.7.4.2.7.5 1 .8-.1.1-.3.1-.4.2-.3.2-.6.5-.8.7-.1.1-.2.3-.3.4.5-.1 1.1-.1 1.6-.1s1.1 0 1.6.1c-.1-.2-.2-.3-.3-.4-.2-.2-.5-.4-.8-.7-.1-.1-.3-.1-.4-.2.3-.3.6-.6 1-.8.5-.2 1-.5 1.5-.7.1 0 .3 0 .4-.1 1 .1 1.9.3 2.7.6-.4.2-.8.4-1.2.6-.1.1-.3.1-.4.2 1 .7 1.8 1.5 2.4 2.5.1.1.1.2.2.3 1.2-.2 2.3-.5 3.3-1.1-.3-1.4-.9-2.7-1.8-3.8zM5.5 10.2c-.7 0-1.3-.6-1.3-1.4s.6-1.4 1.3-1.4 1.3.6 1.3 1.4-.6 1.4-1.3 1.4zm5 0c-.7 0-1.3-.6-1.3-1.4s.6-1.4 1.3-1.4 1.3.6 1.3 1.4-.6 1.4-1.3 1.4z',
                'docker': 'M1.5 6.5h2v2h-2zm3 0h2v2h-2zm3 0h2v2h-2zm3 0h2v2h-2zm3 0h1v2h-1zm-12 3h2v2h-2zm3 0h2v2h-2zm3 0h2v2h-2zm3 0h2v2h-2zm3-3h1v2h-1z',
                'python': 'M7.5 0C5.5 0 3.5.5 2.5 1.5c-1 1-1.5 3-1.5 5 0 2 1 4 2.5 5 .5.5 1.5 1 2.5 1h5c1 0 2-.5 2.5-1 1.5-1 2.5-3 2.5-5 0-2-.5-4-1.5-5C12.5.5 10.5 0 8.5 0zm0 2h1v1h-1V2zm3 1v1h-1V3h1zM6 4h5c1 0 2 .5 2 1.5V7c0 1-1 1.5-2 1.5H6c-1 0-2-.5-2-1.5V5.5c0-1 1-1.5 2-1.5zm-2 2v1h1V6H4zm6 0v1h1V6h-1z',
                'rust': 'M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z',
            }
            
            if logo in logos:
                logo_svg = f'''<svg x="5" y="2" width="16" height="16" viewBox="0 0 16 16" fill="white">
                    <path d="{logos[logo]}"/>
                </svg>'''
        
        # ============================================================================
        # GÉNÉRATION DU SVG
        # ============================================================================
        
        # Dégradé pour l'effet 3D
        gradient = f'''
        <linearGradient id="smooth" x2="0" y2="100%">
            <stop offset="0" stop-color="#fff" stop-opacity=".7"/>
            <stop offset=".1" stop-color="#aaa" stop-opacity=".1"/>
            <stop offset=".9" stop-color="#000" stop-opacity=".3"/>
            <stop offset="1" stop-color="#000" stop-opacity=".5"/>
        </linearGradient>
        '''
        
        # Badge de base
        svg = f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" 
            width="{total_width}" height="{height}" role="img" aria-label="{label}: {value}">
            <title>{label}: {value}</title>
            {gradient}
            <rect rx="{border_radius}" width="{total_width}" height="{height}" fill="#555"/>
            <rect rx="{border_radius}" x="{label_width}" width="{value_width}" height="{height}" fill="{main_color}"/>
            <rect rx="{border_radius}" width="{total_width}" height="{height}" fill="url(#smooth)"/>
            {logo_svg}
            <g fill="#fff" text-anchor="middle" font-family="'DejaVu Sans', 'Verdana', 'Geneva', sans-serif" 
                font-size="{font_size}" font-weight="500">
                <text x="{label_width/2 + (16 if logo else 0)}" y="{height - 6}">{label}</text>
                <text x="{label_width + value_width/2}" y="{height - 6}">{value}</text>
            </g>
        </svg>'''
        
        # ============================================================================
        # LIEN HYPERTEXTE (si spécifié)
        # ============================================================================
        
        if link:
            svg = f'''<a href="{link}" target="_blank">
                {svg}
            </a>'''
        
        # ============================================================================
        # FORMAT DE RÉPONSE
        # ============================================================================
        
        # Headers de cache (30 minutes)
        headers = {
            'Cache-Control': 'public, max-age=1800',
            'X-Badge-Generator': 'Zarch-Hub-v5.2',
            'Access-Control-Allow-Origin': '*'
        }
        
        if format == 'json':
            # Retourner les métadonnées du badge au format JSON
            return jsonify({
                'label': label,
                'value': value,
                'color': color,
                'color_hex': main_color,
                'label_color': label_bg,
                'style': style,
                'logo': logo,
                'schemaVersion': 1,
                'labelColor': label_bg,
                'color': main_color,
                'cacheSeconds': 1800
            })
        elif format == 'png':
            # Convertir SVG en PNG (nécessite cairosvg ou autre bibliothèque)
            # Pour l'instant, on redirige vers Shields.io pour le PNG
            return redirect(f'https://img.shields.io/badge/{label}-{value}-{color}.png')
        else:
            # SVG par défaut
            return Response(svg, mimetype='image/svg+xml', headers=headers)
            
    except Exception as e:
        app.logger.error(f"Badge generation error: {e}")
        
        # Badge d'erreur
        error_svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="120" height="20">
            <rect rx="3" width="120" height="20" fill="#e05d44"/>
            <g fill="#fff" text-anchor="middle" font-family="sans-serif" font-size="11">
                <text x="60" y="14">error: {str(e)[:20]}</text>
            </g>
        </svg>'''
        
        return Response(error_svg, mimetype='image/svg+xml'), 500






















# FORUM

# ============================================================================
# FORUM - ROUTES PRINCIPALES
# ============================================================================

@app.route('/forum')
def forum_page():
    """Page principale du forum avec catégories et topics"""
    try:
        # Charger les topics depuis GitHub
        forum_db = GitHubManager.read_from_github('forum/topics.json', {
            'topics': [],
            'categories': [
                {'name': 'general', 'label': 'General Discussion', 'icon': 'comments', 'count': 0},
                {'name': 'help', 'label': 'Help & Support', 'icon': 'question-circle', 'count': 0},
                {'name': 'packages', 'label': 'Package Development', 'icon': 'code', 'count': 0},
                {'name': 'goscript', 'label': 'Goscript Language', 'icon': 'microchip', 'count': 0},
                {'name': 'golem', 'label': 'Golem Package Manager', 'icon': 'box', 'count': 0},
                {'name': 'showcase', 'label': 'Project Showcase', 'icon': 'star', 'count': 0},
                {'name': 'tutorials', 'label': 'Tutorials & Guides', 'icon': 'graduation-cap', 'count': 0},
                {'name': 'feedback', 'label': 'Feedback & Suggestions', 'icon': 'lightbulb', 'count': 0}
            ]
        })
        _normalize_forum_categories(forum_db)

        # Récupérer les paramètres
        page = request.args.get('page', 1, type=int)
        category = request.args.get('category', 'all')
        tag = request.args.get('tag', '')
        sort = request.args.get('sort', 'latest')  # latest, popular, solved
        per_page = 20

        topics = forum_db.get('topics', [])
        categories = forum_db.get('categories', [])

        # Filtrer par catégorie
        if category != 'all':
            topics = [t for t in topics if t.get('category') == category]

        # Filtrer par tag
        if tag:
            topics = [t for t in topics if tag in t.get('tags', [])]

        # Trier
        if sort == 'popular':
            topics.sort(key=lambda x: x.get('views', 0), reverse=True)
        elif sort == 'solved':
            topics.sort(key=lambda x: (not x.get('solved', False), -x.get('views', 0)))
        else:  # latest
            topics.sort(key=lambda x: x.get('created_at', ''), reverse=True)

        # Marquer les topics épinglés en premier
        pinned = [t for t in topics if t.get('pinned')]
        unpinned = [t for t in topics if not t.get('pinned')]
        topics = pinned + unpinned

        # Pagination
        total_topics = len(topics)
        total_pages = max(1, (total_topics + per_page - 1) // per_page)
        start = (page - 1) * per_page
        end = start + per_page
        paginated_topics = topics[start:end]

        # Mettre à jour les compteurs de catégories
        for cat in categories:
            cat['count'] = len([t for t in forum_db.get('topics', []) 
                               if t.get('category') == cat['name']])

        # Statistiques globales
        total_replies = sum(t.get('reply_count', 0) for t in forum_db.get('topics', []))
        total_users = len(set(t.get('author', '') for t in forum_db.get('topics', [])))
        solved_count = len([t for t in forum_db.get('topics', []) if t.get('solved')])

        return render_template('forum.html',
                             topics=paginated_topics,
                             categories=categories,
                             total_topics=total_topics,
                             total_replies=total_replies,
                             total_users=total_users,
                             solved_count=solved_count,
                             current_category=category,
                             current_tag=tag,
                             current_sort=sort,
                             page=page,
                             total_pages=total_pages,
                             now=datetime.now(),
                             user=session.get('user'))

    except Exception as e:
        app.logger.error(f"Forum error: {e}")
        return render_template('forum.html',
                             topics=[],
                             categories=[],
                             total_topics=0,
                             total_replies=0,
                             total_users=0,
                             solved_count=0,
                             current_category='all',
                             current_tag='',
                             current_sort='latest',
                             page=1,
                             total_pages=1,
                             now=datetime.now(),
                             user=session.get('user'))


@app.route('/forum/topic/<slug>')
def forum_topic(slug):
    """Page de détail d'un topic avec ses replies"""
    try:
        forum_db = GitHubManager.read_from_github('forum/topics.json', {'topics': []})
        _normalize_forum_categories(forum_db)
        topics = forum_db.get('topics', [])
        
        # Trouver le topic
        topic = next((t for t in topics if t.get('slug') == slug), None)
        
        if not topic:
            abort(404, description="Topic not found")
        
        # Incrémenter les vues
        topic['views'] = topic.get('views', 0) + 1
        GitHubManager.save_to_github('forum/topics.json', forum_db, f"View topic: {slug}")
        
        # Charger les replies
        replies_db = GitHubManager.read_from_github(f'forum/replies/{slug}.json', {'replies': []})
        replies = replies_db.get('replies', [])
        
        # Pagination des replies
        page = request.args.get('page', 1, type=int)
        per_page = 15
        total_replies = len(replies)
        total_pages = max(1, (total_replies + per_page - 1) // per_page)
        start = (page - 1) * per_page
        end = start + per_page
        paginated_replies = replies[start:end]
        topic_html = MarkdownRenderer.render(str(topic.get('content') or ''))
        formatted_replies = []
        for reply in paginated_replies:
            formatted_reply = dict(reply)
            formatted_reply['content_html'] = MarkdownRenderer.render(
                str(reply.get('content') or '')
            )
            formatted_replies.append(formatted_reply)
        
        return render_template('forum_topic.html',
                             topic=topic,
                             topic_html=topic_html,
                             replies=formatted_replies,
                             current_page=page,
                             total_pages=total_pages,
                             total_replies=total_replies,
                             now=datetime.now(),
                             user=session.get('user'))
    
    except Exception as e:
        app.logger.error(f"Forum topic error: {e}")
        abort(500)


@app.route('/forum/new', methods=['GET', 'POST'])
def forum_new():
    """Création d'un nouveau topic"""
    if not session.get('user'):
        flash('Please login to create a topic', 'info')
        return redirect('/login?next=/forum/new')
    
    if request.method == 'POST':
        try:
            title = request.form.get('title', '').strip()
            category = request.form.get('category', '').strip()
            content = request.form.get('content', '').strip()
            tags_raw = request.form.get('tags', '').strip()
            
            # Validation
            if not title or len(title) < 10:
                flash('Title must be at least 10 characters', 'error')
                return render_template('forum_new.html', user=session.get('user'))
            
            if not category:
                flash('Please select a category', 'error')
                return render_template('forum_new.html', user=session.get('user'))
            
            if not content or len(content) < 20:
                flash('Content must be at least 20 characters', 'error')
                return render_template('forum_new.html', user=session.get('user'))
            
            # Parser les tags
            tags = [t.strip().lower().replace(' ', '-')[:30] 
                   for t in tags_raw.split(',') if t.strip()][:5]
            
            # Créer le slug
            slug = re.sub(r'[^a-z0-9-]', '', title.lower().replace(' ', '-'))[:80]
            slug = slug.strip('-')
            
            # Vérifier l'unicité du slug
            forum_db = GitHubManager.read_from_github('forum/topics.json', {'topics': []})
            _normalize_forum_categories(forum_db)
            existing_slugs = [t.get('slug') for t in forum_db.get('topics', [])]
            
            if slug in existing_slugs:
                slug = f"{slug}-{uuid.uuid4().hex[:6]}"
            
            # Créer le topic
            new_topic = {
                'id': str(uuid.uuid4()),
                'slug': slug,
                'title': SecurityUtils.escape_text(title),
                'author': session['user']['username'],
                'category': category,
                'content': content,  # Stocké en Markdown
                'tags': tags,
                'views': 0,
                'reply_count': 0,
                'pinned': False,
                'solved': False,
                'locked': False,
                'created_at': datetime.now().isoformat(),
                'updated_at': datetime.now().isoformat(),
                'last_reply_at': None,
                'last_reply_by': None
            }
            
            forum_db['topics'].append(new_topic)
            
            if GitHubManager.save_to_github('forum/topics.json', forum_db, 
                                           f"New topic: {title}"):
                flash('Topic created successfully! [success]', 'success')
                return redirect(f'/forum/topic/{slug}')
            else:
                flash('Failed to create topic. Please try again.', 'error')
                
        except Exception as e:
            app.logger.error(f"Forum new topic error: {e}")
            flash('An error occurred. Please try again.', 'error')
    
    return render_template('forum_new.html', user=session.get('user'))


@app.route('/forum/topic/<slug>/reply', methods=['POST'])
def forum_reply(slug):
    """Ajouter une réponse à un topic"""
    if not session.get('user'):
        return jsonify({'error': 'Login required'}), 401
    
    try:
        content = request.form.get('content', '').strip()
        
        if not content or len(content) < 10:
            flash('Reply must be at least 10 characters', 'error')
            return redirect(f'/forum/topic/{slug}')
        
        # Vérifier que le topic existe
        forum_db = GitHubManager.read_from_github('forum/topics.json', {'topics': []})
        topic = next((t for t in forum_db.get('topics', []) if t.get('slug') == slug), None)
        
        if not topic:
            abort(404)
        
        if topic.get('locked'):
            flash('This topic is locked.', 'error')
            return redirect(f'/forum/topic/{slug}')
        
        # Créer la reply
        new_reply = {
            'id': str(uuid.uuid4()),
            'topic_slug': slug,
            'author': session['user']['username'],
            'content': content,
            'likes': 0,
            'liked_by': [],
            'is_solution': False,
            'created_at': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat()
        }
        
        # Sauvegarder la reply
        replies_db = GitHubManager.read_from_github(f'forum/replies/{slug}.json', {'replies': []})
        replies_db['replies'].append(new_reply)
        GitHubManager.save_to_github(f'forum/replies/{slug}.json', replies_db, 
                                    f"New reply in: {slug}")
        
        # Mettre à jour le topic
        topic['reply_count'] = len(replies_db['replies'])
        topic['last_reply_at'] = datetime.now().isoformat()
        topic['last_reply_by'] = session['user']['username']
        topic['updated_at'] = datetime.now().isoformat()
        GitHubManager.save_to_github('forum/topics.json', forum_db, f"Update topic: {slug}")
        
        flash('Reply posted successfully!', 'success')
        
    except Exception as e:
        app.logger.error(f"Forum reply error: {e}")
        flash('Failed to post reply.', 'error')
    
    return redirect(f'/forum/topic/{slug}')


@app.route('/forum/topic/<slug>/solution', methods=['POST'])
def forum_mark_solution(slug):
    """Marquer une reply comme solution"""
    if not session.get('user'):
        return jsonify({'error': 'Login required'}), 401
    
    try:
        data = request.get_json()
        reply_id = data.get('reply_id')
        
        if not reply_id:
            return jsonify({'error': 'reply_id required'}), 400
        
        # Vérifier que le topic existe et que l'utilisateur est l'auteur
        forum_db = GitHubManager.read_from_github('forum/topics.json', {'topics': []})
        topic = next((t for t in forum_db.get('topics', []) if t.get('slug') == slug), None)
        
        if not topic:
            return jsonify({'error': 'Topic not found'}), 404
        
        if topic['author'] != session['user']['username']:
            return jsonify({'error': 'Only the topic author can mark a solution'}), 403
        
        # Mettre à jour les replies
        replies_db = GitHubManager.read_from_github(f'forum/replies/{slug}.json', {'replies': []})
        
        for reply in replies_db.get('replies', []):
            if reply['id'] == reply_id:
                reply['is_solution'] = True
            else:
                reply['is_solution'] = False
        
        GitHubManager.save_to_github(f'forum/replies/{slug}.json', replies_db, 
                                    f"Mark solution in: {slug}")
        
        # Marquer le topic comme résolu
        topic['solved'] = True
        GitHubManager.save_to_github('forum/topics.json', forum_db, f"Solved: {slug}")
        
        return jsonify({'success': True})
        
    except Exception as e:
        app.logger.error(f"Mark solution error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/forum/topic/<slug>/like/<reply_id>', methods=['POST'])
def forum_like_reply(slug, reply_id):
    """Liker/Unliker une reply"""
    if not session.get('user'):
        return jsonify({'error': 'Login required'}), 401
    
    try:
        username = session['user']['username']
        
        replies_db = GitHubManager.read_from_github(f'forum/replies/{slug}.json', {'replies': []})
        
        for reply in replies_db.get('replies', []):
            if reply['id'] == reply_id:
                liked_by = reply.get('liked_by', [])
                
                if username in liked_by:
                    # Unlike
                    liked_by.remove(username)
                    reply['likes'] = max(0, reply.get('likes', 1) - 1)
                    action = 'unliked'
                else:
                    # Like
                    liked_by.append(username)
                    reply['likes'] = reply.get('likes', 0) + 1
                    action = 'liked'
                
                reply['liked_by'] = liked_by
                break
        
        GitHubManager.save_to_github(f'forum/replies/{slug}.json', replies_db, 
                                    f"Like reply in: {slug}")
        
        return jsonify({'success': True, 'action': action})
        
    except Exception as e:
        app.logger.error(f"Like reply error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/forum/topic/<slug>/edit', methods=['GET', 'POST'])
def forum_edit_topic(slug):
    """Éditer un topic (auteur seulement)"""
    if not session.get('user'):
        flash('Please login to edit', 'info')
        return redirect('/login')
    
    forum_db = GitHubManager.read_from_github('forum/topics.json', {'topics': []})
    topic = next((t for t in forum_db.get('topics', []) if t.get('slug') == slug), None)
    
    if not topic:
        abort(404)
    
    if topic['author'] != session['user']['username']:
        flash('You can only edit your own topics', 'error')
        return redirect(f'/forum/topic/{slug}')
    
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        category = request.form.get('category', '').strip()
        content = request.form.get('content', '').strip()
        tags_raw = request.form.get('tags', '').strip()
        
        if title and len(title) >= 10:
            topic['title'] = SecurityUtils.escape_text(title)
        if category:
            topic['category'] = category
        if content and len(content) >= 20:
            topic['content'] = content
        if tags_raw:
            topic['tags'] = [t.strip().lower().replace(' ', '-')[:30] 
                           for t in tags_raw.split(',') if t.strip()][:5]
        
        topic['updated_at'] = datetime.now().isoformat()
        GitHubManager.save_to_github('forum/topics.json', forum_db, f"Edit topic: {slug}")
        
        flash('Topic updated!', 'success')
        return redirect(f'/forum/topic/{slug}')
    
    return render_template('forum_edit.html', topic=topic, user=session.get('user'))


@app.route('/forum/topic/<slug>/delete', methods=['POST'])
def forum_delete_topic(slug):
    """Supprimer un topic (auteur ou admin)"""
    if not session.get('user'):
        return jsonify({'error': 'Login required'}), 401
    
    forum_db = GitHubManager.read_from_github('forum/topics.json', {'topics': []})
    topic = next((t for t in forum_db.get('topics', []) if t.get('slug') == slug), None)
    
    if not topic:
        return jsonify({'error': 'Topic not found'}), 404
    
    # Vérifier les permissions
    is_author = topic['author'] == session['user']['username']
    is_admin = session['user'].get('role') == 'admin'
    
    if not is_author and not is_admin:
        return jsonify({'error': 'Permission denied'}), 403
    
    # Supprimer le topic
    forum_db['topics'] = [t for t in forum_db['topics'] if t.get('slug') != slug]
    GitHubManager.save_to_github('forum/topics.json', forum_db, f"Delete topic: {slug}")
    
    # Supprimer les replies
    GitHubManager.save_to_github(f'forum/replies/{slug}.json', {'replies': []}, 
                                f"Delete replies for: {slug}")
    
    flash('Topic deleted', 'success')
    return redirect('/forum')


@app.route('/forum/reply/<slug>/<reply_id>/edit', methods=['POST'])
def forum_edit_reply(slug, reply_id):
    """Éditer une reply"""
    if not session.get('user'):
        return jsonify({'error': 'Login required'}), 401
    
    try:
        content = request.form.get('content', '').strip()
        
        if not content or len(content) < 10:
            return jsonify({'error': 'Reply must be at least 10 characters'}), 400
        
        replies_db = GitHubManager.read_from_github(f'forum/replies/{slug}.json', {'replies': []})
        
        for reply in replies_db.get('replies', []):
            if reply['id'] == reply_id:
                if reply['author'] != session['user']['username']:
                    return jsonify({'error': 'Permission denied'}), 403
                
                reply['content'] = content
                reply['updated_at'] = datetime.now().isoformat()
                break
        
        GitHubManager.save_to_github(f'forum/replies/{slug}.json', replies_db, 
                                    f"Edit reply in: {slug}")
        
        return jsonify({'success': True})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/forum/search')
def forum_search():
    """Recherche dans le forum"""
    query = request.args.get('q', '').strip().lower()
    
    if not query or len(query) < 2:
        return redirect('/forum')
    
    forum_db = GitHubManager.read_from_github('forum/topics.json', {'topics': []})
    topics = forum_db.get('topics', [])
    
    results = []
    for topic in topics:
        score = 0
        title = topic.get('title', '').lower()
        content = topic.get('content', '').lower()
        tags = ' '.join(topic.get('tags', [])).lower()
        author = topic.get('author', '').lower()
        
        if query in title:
            score += 10
        if query in content:
            score += 5
        if query in tags:
            score += 3
        if query in author:
            score += 2
        
        if score > 0:
            topic['_score'] = score
            results.append(topic)
    
    results.sort(key=lambda x: x.get('_score', 0), reverse=True)
    
    return render_template('forum_search.html',
                         query=query,
                         results=results,
                         total_results=len(results),
                         user=session.get('user'))


@app.route('/forum/topic/<slug>/pin', methods=['POST'])
def forum_pin_topic(slug):
    """Épingler/Désépingler un topic (admin/modérateur)"""
    if not session.get('user'):
        return jsonify({'error': 'Login required'}), 401
    
    if session['user'].get('role') not in ['admin', 'moderator']:
        return jsonify({'error': 'Permission denied'}), 403
    
    forum_db = GitHubManager.read_from_github('forum/topics.json', {'topics': []})
    topic = next((t for t in forum_db.get('topics', []) if t.get('slug') == slug), None)
    
    if not topic:
        return jsonify({'error': 'Topic not found'}), 404
    
    topic['pinned'] = not topic.get('pinned', False)
    GitHubManager.save_to_github('forum/topics.json', forum_db, 
                                f"{'Pin' if topic['pinned'] else 'Unpin'}: {slug}")
    
    return jsonify({'success': True, 'pinned': topic['pinned']})


@app.route('/forum/topic/<slug>/lock', methods=['POST'])
def forum_lock_topic(slug):
    """Verrouiller/Déverrouiller un topic (admin/modérateur)"""
    if not session.get('user'):
        return jsonify({'error': 'Login required'}), 401
    
    if session['user'].get('role') not in ['admin', 'moderator']:
        return jsonify({'error': 'Permission denied'}), 403
    
    forum_db = GitHubManager.read_from_github('forum/topics.json', {'topics': []})
    topic = next((t for t in forum_db.get('topics', []) if t.get('slug') == slug), None)
    
    if not topic:
        return jsonify({'error': 'Topic not found'}), 404
    
    topic['locked'] = not topic.get('locked', False)
    GitHubManager.save_to_github('forum/topics.json', forum_db, 
                                f"{'Lock' if topic['locked'] else 'Unlock'}: {slug}")
    
    return jsonify({'success': True, 'locked': topic['locked']})


# ============================================================================
# FORUM - INITIALISATION
# ============================================================================

def init_forum():
    """Initialise la structure du forum si elle n'existe pas"""
    forum_db = GitHubManager.read_from_github('forum/topics.json', None)
    
    if forum_db is None:
        # Créer la structure initiale
        initial_data = {
            'topics': [
                {
                    'id': str(uuid.uuid4()),
                    'slug': 'welcome-to-zarch-hub-forum',
                    'title': 'Welcome to Zarch Hub Forum!',
                    'author': 'zarch-team',
                    'category': 'general',
                    'content': """# Welcome to the Zarch Hub Forum! [success]

This is the official community forum for **Goscript** and **Golem**.

## What you can do here:
- [comment] Discuss Goscript language features
- [package] Share your packages and get feedback
- [help] Ask for help with Golem
- [goal] Showcase your projects
- [tip] Suggest improvements

## Rules:
1. Be respectful and kind
2. Stay on topic
3. No spam or advertising
4. Use appropriate categories
5. Mark solutions when your question is answered

Happy coding! [launch]""",
                    'tags': ['welcome', 'community', 'rules'],
                    'views': 42,
                    'reply_count': 1,
                    'pinned': True,
                    'solved': False,
                    'locked': False,
                    'created_at': datetime.now().isoformat(),
                    'updated_at': datetime.now().isoformat(),
                    'last_reply_at': None,
                    'last_reply_by': None
                },
                {
                    'id': str(uuid.uuid4()),
                    'slug': 'goscript-v2-released-whats-new',
                    'title': 'Goscript v2.0 Released - What\'s New',
                    'author': 'gopu-inc',
                    'category': 'goscript',
                    'content': """# Goscript v2.0 is here! [launch]

We're excited to announce the release of Goscript v2.0!

## New Features:
- **Async/Await** - Native async support
- **Struct Inheritance** - `extends` keyword
- **Pattern Matching** - Powerful `match` expressions
- **FFI Improvements** - Better C interop
- **Package Manager** - Golem v1.0

[Read the full changelog](/docs)""",
                    'tags': ['goscript', 'release', 'v2'],
                    'views': 156,
                    'reply_count': 3,
                    'pinned': True,
                    'solved': False,
                    'locked': False,
                    'created_at': (datetime.now() - timedelta(days=2)).isoformat(),
                    'updated_at': (datetime.now() - timedelta(hours=5)).isoformat(),
                    'last_reply_at': (datetime.now() - timedelta(hours=1)).isoformat(),
                    'last_reply_by': 'core_dev'
                }
            ],
            'categories': [
                {'name': 'general', 'label': 'General Discussion', 'icon': 'comments', 'count': 1},
                {'name': 'help', 'label': 'Help & Support', 'icon': 'question-circle', 'count': 0},
                {'name': 'packages', 'label': 'Package Development', 'icon': 'code', 'count': 0},
                {'name': 'goscript', 'label': 'Goscript Language', 'icon': 'microchip', 'count': 1},
                {'name': 'golem', 'label': 'Golem Package Manager', 'icon': 'box', 'count': 0},
                {'name': 'showcase', 'label': 'Project Showcase', 'icon': 'star', 'count': 0},
                {'name': 'tutorials', 'label': 'Tutorials & Guides', 'icon': 'graduation-cap', 'count': 0},
                {'name': 'feedback', 'label': 'Feedback & Suggestions', 'icon': 'lightbulb', 'count': 0}
            ]
        }
        
        GitHubManager.save_to_github('forum/topics.json', initial_data, 'Init forum')
        
        # Créer la première reply pour le topic de bienvenue
        welcome_replies = {
            'replies': [
                {
                    'id': str(uuid.uuid4()),
                    'topic_slug': 'welcome-to-zarch-hub-forum',
                    'author': 'gopu-inc',
                    'content': 'Welcome everyone! Feel free to introduce yourself in this topic. We\'re excited to have you here! [success]',
                    'likes': 5,
                    'liked_by': ['zarch-team'],
                    'is_solution': False,
                    'created_at': datetime.now().isoformat(),
                    'updated_at': datetime.now().isoformat()
                }
            ]
        }
        GitHubManager.save_to_github('forum/replies/welcome-to-zarch-hub-forum.json', 
                                    welcome_replies, 'Init welcome replies')
        
        # Mettre à jour le reply_count
        initial_data['topics'][0]['reply_count'] = 1
        GitHubManager.save_to_github('forum/topics.json', initial_data, 'Update reply count')










# ============================================================================
# ROUTE POUR LES BADGES PERSONNALISÉS DES UTILISATEURS
# ============================================================================

@app.route('/badge/custom/<username>/<badge_name>')
def custom_user_badge(username, badge_name):
    """Génère un badge personnalisé créé par un utilisateur"""
    try:
        # Récupérer le badge depuis GitHub
        badges = GitHubManager.read_from_github(f'badges/{username}/badges.json', {})
        badge = badges.get(badge_name.replace('.svg', ''))
        
        if not badge:
            return serve_badge_svg('badge-not_found-red')
        
        # Générer le badge avec les paramètres de l'utilisateur
        return serve_badge_svg(f"{badge['label']}-{badge['value']}-{badge.get('color', 'blue')}")
        
    except Exception as e:
        app.logger.error(f"Custom badge error: {e}")
        return serve_badge_svg('error-server_500-red')


# ============================================================================
# ROUTE POUR LES BADGES DE PACKAGES
# ============================================================================

@app.route('/badge/package/<name>')
def package_badge_redirect(name):
    """Redirige vers Shields.io pour les badges de packages"""
    db = GitHubManager.read_from_github('database/zenv_hub.json', {'packages': []})
    package = next((p for p in db.get('packages', []) if p['name'] == name), None)
    
    if not package:
        return serve_badge_svg('package-not_found-red')
    
    # Rediriger vers Shields.io avec les infos du package
    version = package.get('version', 'unknown')
    downloads = package.get('downloads', 0)
    
    return redirect(f'https://img.shields.io/badge/version-{version}-blue')


# ============================================================================
# ENDPOINT POUR LES MÉTADONNÉES DE BADGES (Compatibilité Shields.io)
# ============================================================================

@app.route('/badge/<path:badge_name>/json')
def badge_json_metadata(badge_name):
    """Retourne les métadonnées du badge au format Shields.io"""
    return serve_badge_svg(badge_name, format='json')


# ============================================================================
# GESTION DES ERREURS
# ============================================================================

@app.errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_server_error(e):
    app.logger.error(f"500 error: {e}")
    return render_template('500.html'), 500

@app.errorhandler(429)
def rate_limit_exceeded(e):
    return jsonify({'error': 'Rate limit exceeded'}), 429

# ============================================================================
# ROUTES DE DÉBOGAGE (À DÉSACTIVER EN PRODUCTION)
# ============================================================================

@app.route('/debug/db')
def debug_db():
    """Debug uniquement - À désactiver en production"""
    if not app.debug:
        abort(404)
    db = GitHubManager.read_from_github('database/zenv_hub.json', {'packages': []})
    return jsonify(db)

@app.route('/debug/token')
def debug_session():
    """Debug uniquement"""
    if not app.debug:
        abort(404)
    return jsonify({
        'session': dict(session),
        'user': session.get('user'),
        'token': session.get('token')
    })
@app.route('/debug/cookies')
def debug_coockies():
    """Route de debug pour vérifier la session"""
    if not app.debug:
        abort(404)
    
    return jsonify({
        'session': dict(session),
        'cookies': dict(request.cookies),
        'user': session.get('user'),
        'token': session.get('token'),
        'has_token_cookie': 'zarch_token' in request.cookies
    })

# ============================================================================
# SETTING COMPLET
# ============================================================================

@app.route('/settings')
@token_required
def settings_dashboard():
    """Dashboard des paramètres"""
    user = g.user
    return render_template('settings/index.html', user=user)


@app.route('/settings/bots', methods=['GET', 'POST'])
@token_required
def settings_bots():
    user = g.user
    username = user.get('username') if isinstance(user, dict) else None
    if (
        not isinstance(username, str)
        or not 1 <= len(username) <= 128
        or any(ord(char) < 32 for char in username)
    ):
        abort(403)

    csrf_token = session.get('bot_panel_csrf')
    if not isinstance(csrf_token, str):
        csrf_token = secrets.token_urlsafe(32)
        session['bot_panel_csrf'] = csrf_token

    issued_token = None
    issued_bot = None
    if request.method == 'POST':
        submitted_csrf = request.form.get('csrf_token', '')
        if not hmac.compare_digest(csrf_token, submitted_csrf):
            abort(400, description='Invalid CSRF token.')
        session['bot_panel_csrf'] = secrets.token_urlsafe(32)
        csrf_token = session['bot_panel_csrf']

        action = request.form.get('action')
        try:
            bots_db = _mcp_bots_db()
            if action == 'create':
                if len(MCP_API_TOKEN) < 32:
                    raise MCPToolError('Bot API keys are unavailable because MCP is not configured.')
                created = _mcp_create_bot(
                    request.form.get('label'),
                    request.form.getlist('scopes'),
                    owner=username,
                )
                issued_token = created.pop('token')
                issued_bot = created
                flash('Bot key created. Copy the secret now; it cannot be shown again.', 'success')
            elif action == 'revoke':
                bot_id = request.form.get('bot_id', '')
                bot = next((
                    entry for entry in bots_db['bots']
                    if isinstance(entry, dict)
                    and entry.get('bot_id') == bot_id
                    and str(entry.get('owner', '')).casefold() == username.casefold()
                ), None)
                if not bot:
                    raise MCPToolError('Bot key not found for this account.')
                if bot.get('enabled', True):
                    bot['enabled'] = False
                    bot['revoked_at'] = datetime.now().isoformat()
                    if not GitHubManager.save_to_github(
                        MCP_BOTS_PATH, bots_db, f'Revoke user bot {bot_id}'
                    ):
                        raise MCPToolError('The bot key could not be revoked.')
                flash('Bot key revoked.', 'success')
            else:
                raise MCPToolError('Choose a valid bot key action.')
        except MCPToolError as error:
            flash(str(error), 'error')
        except Exception:
            app.logger.exception('Could not update bot keys for account %s', username)
            abort(503, description='Bot key storage is temporarily unavailable.')

    try:
        bots_db = _mcp_bots_db()
    except MCPToolError:
        app.logger.exception('Could not load bot keys for account %s', username)
        abort(503, description='Bot key storage is temporarily unavailable.')
    bots = [
        bot for bot in bots_db['bots']
        if isinstance(bot, dict)
        and str(bot.get('owner', '')).casefold() == username.casefold()
    ]
    response = make_response(render_template(
        'settings/bots.html',
        user=user,
        bots=sorted(bots, key=lambda bot: str(bot.get('created_at', '')), reverse=True),
        csrf_token=csrf_token,
        issued_token=issued_token,
        issued_bot=issued_bot,
        mcp_enabled=len(MCP_API_TOKEN) >= 32,
    ))
    response.headers['Cache-Control'] = 'no-store'
    return response


@app.route('/settings/profile', methods=['GET', 'POST'])
@token_required
def settings_profile():
    """Paramètres du profil"""
    username = g.user['username']
    db = GitHubManager.read_from_github('database/users.json', {'users': []})
    if not isinstance(db, dict) or not isinstance(db.get('users'), list):
        app.logger.error("Profile settings could not load the user database")
        abort(503)

    user = next((
        entry for entry in db['users']
        if isinstance(entry, dict) and entry.get('username') == username
    ), None)
    if not user:
        abort(404)

    if request.method == 'POST':
        user['display_name'] = request.form.get('display_name', username).strip()[:80] or username
        user['bio'] = request.form.get('bio', '').strip()[:500]
        website = request.form.get('website', '').strip()[:2048]
        if website:
            parsed_website = urlparse(website)
            if parsed_website.scheme.lower() not in ('http', 'https') or not parsed_website.netloc:
                flash('Website links must use http:// or https://.', 'error')
                return render_template('settings/profile.html', user=user)
        user['website'] = website
        user['twitter'] = request.form.get('twitter', '').strip()[:100]
        user['github'] = request.form.get('github', '').strip()[:100]

        avatar = request.files.get('avatar')
        if avatar and avatar.filename:
            image_data = avatar.stream.read(MAX_PROFILE_IMAGE_BYTES + 1)
            if len(image_data) > MAX_PROFILE_IMAGE_BYTES:
                flash('Profile photos must be 4 MB or smaller.', 'error')
                return render_template('settings/profile.html', user=user)

            normalized_image = normalize_profile_image(image_data)
            if not normalized_image:
                flash('Choose a valid PNG, JPEG, or WebP image.', 'error')
                return render_template('settings/profile.html', user=user)
            extension, image_data = normalized_image

            user_key = hashlib.sha256(username.casefold().encode('utf-8')).hexdigest()[:24]
            avatar_path = f"avatars/{user_key}/{secrets.token_hex(16)}.{extension}"
            if not GitHubManager.save_to_github(
                avatar_path,
                image_data,
                f"Update profile photo for {username}"
            ):
                flash('The profile photo could not be uploaded. Please try again.', 'error')
                return render_template('settings/profile.html', user=user)

            raw_branch = quote(SecurityConfig.GITHUB_BRANCH, safe='')
            raw_path = quote(avatar_path, safe='/')
            user['avatar_url'] = (
                f"https://raw.githubusercontent.com/{SecurityConfig.GITHUB_REPO}/"
                f"{raw_branch}/{raw_path}"
            )

        user['updated_at'] = datetime.now().isoformat()
        if not GitHubManager.save_to_github(
            'database/users.json',
            db,
            f"Profile update: {username}"
        ):
            flash('Your profile could not be saved. Please try again.', 'error')
            return render_template('settings/profile.html', user=user)

        flash('Profile updated successfully!', 'success')
        return redirect('/settings/profile')
    
    return render_template('settings/profile.html', user=user)

@app.route('/settings/security', methods=['GET', 'POST'])
@token_required
def settings_security():
    """Paramètres de sécurité"""
    user = g.user
    return render_template('settings/security.html', user=user)


@app.route('/settings/golem-token', methods=['GET', 'POST'])
@token_required
def settings_golem_token():
    """Create or revoke the user's long-lived Golem personal token."""
    username = g.user.get('username', '')
    user = g.user
    issued_token = None
    csrf_token = session.get('golem_token_csrf')
    if not isinstance(csrf_token, str):
        csrf_token = secrets.token_urlsafe(32)
        session['golem_token_csrf'] = csrf_token
    if request.method == 'POST':
        submitted_csrf = request.form.get('csrf_token', '')
        if not hmac.compare_digest(csrf_token, submitted_csrf):
            abort(400, description='Invalid CSRF token.')
        csrf_token = secrets.token_urlsafe(32)
        session['golem_token_csrf'] = csrf_token
        action = request.form.get('action', 'create')
        if action == 'revoke':
            if SecurityUtils.revoke_personal_tokens_for_user(username):
                flash('All Golem tokens for this account were revoked.', 'success')
            else:
                flash('The Golem tokens could not be revoked right now.', 'error')
        else:
            db = GitHubManager.read_from_github('database/users.json', {'users': []})
            if not isinstance(db, dict):
                db = {'users': []}
            account = next((entry for entry in db.get('users', []) if isinstance(entry, dict) and entry.get('username') == username), None)
            password = request.form.get('password', '')
            if not account or not SecurityUtils.check_password(password, account.get('password', '')):
                flash('Enter your current password to create a Golem token.', 'error')
            else:
                try:
                    issued_token = SecurityUtils.generate_personal_token(username, account.get('role', 'user'))
                    flash('Token created. Copy it now because it is shown only once.', 'success')
                except Exception:
                    app.logger.exception('Could not create Golem token for %s', username)
                    flash('The Golem token could not be created right now.', 'error')
    response = make_response(render_template(
        'settings/golem_token.html',
        user=user,
        issued_token=issued_token,
        csrf_token=csrf_token,
    ))
    response.headers['Cache-Control'] = 'no-store'
    return response

@app.route('/settings/notifications', methods=['GET', 'POST'])
@token_required
def settings_notifications():
    """Paramètres des notifications"""
    user = g.user
    return render_template('settings/notifications.html', user=user)

@app.route('/settings/badges')
@token_required
def settings_badges():
    """Gestion des badges personnalisés"""
    user = g.user
    badges = GitHubManager.read_from_github(f'badges/{user["username"]}/badges.json', {})
    return render_template('settings/badges.html', user=user, badges=badges)

@app.route('/settings/badges/<badge_name>')
@token_required
def settings_badge_detail(badge_name):
    """Détail d'un badge"""
    user = g.user
    badges = GitHubManager.read_from_github(f'badges/{user["username"]}/badges.json', {})
    badge = badges.get(badge_name)
    
    if not badge:
        abort(404)
    
    return render_template('settings/badge_detail.html', user=user, badge=badge, name=badge_name)

@app.route('/settings/badges/<badge_name>/delete', methods=['POST'])
@token_required
def settings_badge_delete(badge_name):
    """Supprimer un badge"""
    user = g.user
    badges = GitHubManager.read_from_github(f'badges/{user["username"]}/badges.json', {})
    
    if badge_name in badges:
        del badges[badge_name]
        GitHubManager.save_to_github(
            f'badges/{user["username"]}/badges.json', 
            badges, 
            f"Deleted badge: {badge_name}"
        )
        flash('Badge deleted', 'success')
    
    return redirect('/settings/badges')

@app.route('/settings/delete-account', methods=['POST'])
@token_required
def settings_delete_account():
    """Supprimer définitivement le compte utilisateur"""
    user = g.user
    username = user['username']
    
    try:
        # 1. Vérification du mot de passe (sécurité)
        password = request.form.get('password')
        if not password:
            flash('Password is required to delete account', 'error')
            return redirect('/settings/danger')
        
        # Vérifier le mot de passe (à adapter selon ton système d'auth)
        db = GitHubManager.read_from_github('database/users.json', {'users': []})
        user_data = next((u for u in db['users'] if u['username'] == username), None)
        
        if not user_data:
            flash('User not found', 'error')
            return redirect('/settings')
        
        # Vérifier le mot de passe (si tu utilises bcrypt)
        # if not SecurityUtils.check_password(password, user_data['password']):
        #     flash('Invalid password', 'error')
        #     return redirect('/settings/danger')
        
        # 2. Demander confirmation (déjà géré par le formulaire)
        
        # 3. Supprimer tous les packages de l'utilisateur
        packages_db = GitHubManager.read_from_github('database/zenv_hub.json', {'packages': []})
        user_packages = [p for p in packages_db.get('packages', []) if p.get('author') == username]
        
        deleted_packages = 0
        for package in user_packages:
            package_name = package['name']
            
            # Supprimer le fichier du package
            package_path = f"packages/{package.get('scope', 'public')}/{package_name}/{package_name}-{package['version']}-{package.get('release', 'r0')}-{package.get('arch', 'x86_64')}.tar.bool"
            GitHubManager.delete_from_github(package_path, f"Deleted package {package_name} (account deletion)")
            
            # Supprimer les reviews du package
            GitHubManager.delete_from_github(f'reviews/{package_name}.json', f"Deleted reviews for {package_name}")
            
            deleted_packages += 1
        
        # 4. Supprimer tous les badges personnalisés
        badges = GitHubManager.read_from_github(f'badges/{username}/badges.json', {})
        if badges:
            for badge_name in badges.keys():
                # Log la suppression (pas besoin de supprimer individuellement)
                pass
            GitHubManager.delete_from_github(f'badges/{username}/badges.json', f"Deleted all badges for {username}")
            GitHubManager.delete_from_github(f'badges/{username}/', f"Deleted badge directory for {username}")
        
        # 5. Supprimer les reviews laissées par l'utilisateur
        # Parcourir tous les packages pour supprimer les reviews de l'utilisateur
        all_packages = packages_db.get('packages', [])
        for package in all_packages:
            reviews = GitHubManager.read_from_github(f'reviews/{package["name"]}.json', {'reviews': [], 'average': 0})
            if reviews.get('reviews'):
                original_count = len(reviews['reviews'])
                reviews['reviews'] = [r for r in reviews['reviews'] if r.get('username') != username]
                
                if len(reviews['reviews']) < original_count:
                    # Recalculer la moyenne
                    if reviews['reviews']:
                        total = sum(r['rating'] for r in reviews['reviews'])
                        reviews['average'] = total / len(reviews['reviews'])
                    else:
                        reviews['average'] = 0
                    
                    GitHubManager.save_to_github(
                        f'reviews/{package["name"]}.json',
                        reviews,
                        f"Removed reviews by {username} (account deletion)"
                    )
        
        # 6. Supprimer l'utilisateur de la base de données
        db['users'] = [u for u in db['users'] if u['username'] != username]
        
        # 7. Sauvegarder la base de données mise à jour
        GitHubManager.save_to_github('database/users.json', db, f"Deleted user: {username}")
        
        # 8. Nettoyer la session et les cookies
        session.clear()
        
        # Créer une réponse de redirection
        response = make_response(redirect('/'))
        
        # Supprimer le cookie
        CookieManager.delete_secure_cookie(response, 'zarch_token')
        
        # 9. Journaliser l'action
        app.logger.info(f"Account deleted: {username} (deleted {deleted_packages} packages)")
        
        # 10. Message de confirmation
        flash('Your account has been permanently deleted. We\'re sorry to see you go!', 'info')
        
        return response
        
    except Exception as e:
        app.logger.error(f"Error deleting account {username}: {e}")
        flash(f'Error deleting account: {str(e)}', 'error')
        return redirect('/settings')

# ============================================================================
# ROUTES DE TEST POUR LES COOKIES
# ============================================================================

@app.route('/debug/cookies')
def debug_cookies():
    """Route de debug pour vérifier les cookies"""
    if not app.debug:
        abort(404)
    
    # Récupérer les cookies
    cookies = dict(request.cookies)
    
    # Tenter de déchiffrer le token
    token = CookieManager.get_secure_cookie(request, 'zarch_token')
    
    # Informations sur la session
    session_info = dict(session)
    
    return jsonify({
        'cookies': cookies,
        'has_zarch_token': 'zarch_token' in cookies,
        'decrypted_token': token,
        'session': session_info,
        'user': session.get('user'),
        'fernet_key_configured': bool(SecurityConfig.FERNET_KEY),
        'cookie_secure': app.config.get('SESSION_COOKIE_SECURE'),
        'cookie_samesite': app.config.get('SESSION_COOKIE_SAMESITE')
    })

@app.route('/debug/set-test-cookie')
def debug_set_test_cookie():
    """Route de test pour définir un cookie"""
    if not app.debug:
        abort(404)
    
    response = make_response(jsonify({'message': 'Test cookie set'}))
    
    # Définir un cookie de test
    CookieManager.set_secure_cookie(response, 'test_cookie', 'test_value_123', 3600)
    
    return response

@app.route('/clear-cookies')
def clear_all_cookies():
    """Route temporaire pour forcer la suppression des cookies"""
    response = make_response(redirect('/'))
    
    # Supprimer tous les cookies problématiques
    response.set_cookie('zarch_token', '', expires=0, path='/')
    response.set_cookie('zarch_session', '', expires=0, path='/')
    response.set_cookie('session', '', expires=0, path='/')
    
    # Utiliser votre CookieManager
    CookieManager.delete_secure_cookie(response, 'zarch_token')
    
    # Nettoyer la session
    session.clear()
    
    flash('Cookies nettoyés avec succès ! Veuillez vous reconnecter.', 'success')
    return response
# ============================================================================
# INITIALISATION
# ============================================================================

def init_storage():
    """Initialise les dossiers de stockage"""
    os.makedirs('/tmp/zarch_uploads', exist_ok=True)
    os.makedirs('/tmp/zarch_temp', exist_ok=True)
    
    # Vérifier la base de données GitHub
    if not GitHubManager.read_from_github('database/zenv_hub.json'):
        GitHubManager.save_to_github('database/zenv_hub.json', {
            'packages': [],
            'version': '5.2',
            'updated_at': datetime.now().isoformat()
        })

if __name__ == '__main__':
    init_storage()
    init_forum()
    print("[launch] Zarch Server v5.2 Started")
    print("=" * 50)
    print(f"[package] GitHub Repo: {SecurityConfig.GITHUB_REPO}")
    print(f"[lock] Session timeout: {SecurityConfig.SESSION_TIMEOUT}s")
    print(f"[key] Token expiry: {SecurityConfig.TOKEN_EXPIRY}s")
    print(f"[folder] Max upload: {SecurityConfig.MAX_CONTENT_LENGTH // (1024*1024)}MB")
    print(f"[web] API version: /v5.2/")
    print(f"[link] http://localhost:10000")
    print("=" * 50)
    
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 10000)), debug=True)
