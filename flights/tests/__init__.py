import json
from django.core.cache import cache
import flights.views

# Inject cache and json into flights.views namespace for views that reference them
flights.views.cache = cache
flights.views.json = json
