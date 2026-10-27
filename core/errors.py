"""ROLE : Format d'erreur commun de la plateforme.
  - classe ApiError(code, message, details, retryable)
  - table des codes : INVALID_REQUEST 400, UNAUTHORIZED 401, INTERNAL_ERROR 500 (+ codes communs)
  - exception_handler DRF : toute exception (JSON invalide, 404, 405, 500) devient {status:error, request_id, error:{code,message,retryable,details}}
  - jamais de trace technique, jamais la valeur d'un champ invalide dans details

SQUELETTE D'ARCHITECTURE : aucune logique ici. À implémenter par le membre responsable.
"""
