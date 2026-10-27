"""ROLE : Traçabilité et sécurité inter-composants.
  - RequestIdMiddleware : X-Request-ID de l'en-tête (prioritaire), sinon champ request_id du corps, sinon génération `req-<8 hex>` ; renvoyé en en-tête
  - InternalTokenMiddleware : sur /v1/*, compare X-Internal-Token à INTERNAL_TOKEN avec hmac.compare_digest ; absent, faux ou INTERNAL_TOKEN vide → 401 UNAUTHORIZED (échec fermé) ; /health jamais protégé

SQUELETTE D'ARCHITECTURE : aucune logique ici. À implémenter par le membre responsable.
"""
