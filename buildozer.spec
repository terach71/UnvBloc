[app]
title = UnvBloc
package.name = unvbloc
package.domain = org.example
source.dir = .
source.include_exts = py,kv,png,jpg,atlas
source.exclude_dirs = tests, bin, .venv, .github, .vscode, .buildozer, __pycache__, build, dist
version = 0.1.0
requirements = python3,kivy==2.3.0,requests,urllib3,idna,charset-normalizer,certifi
orientation = portrait
fullscreen = 0
android.permissions = INTERNET
android.api = 34
android.minapi = 24
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.allow_backup = False

[buildozer]
log_level = 2
warn_on_root = 1
