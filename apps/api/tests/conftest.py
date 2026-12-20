import os

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "truck_routing.web.settings")
django.setup(set_prefix=False)
