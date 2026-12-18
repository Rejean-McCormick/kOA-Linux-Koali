<!-- KOA:DOC-META:BEGIN GENERATED
{
  "doc_id": "DOC-ML-DEVELOPMENT-REGISTER",
  "document_class": "explanatory_markdown",
  "status": "draft",
  "language": "fr",
  "layer": "documentation_support",
  "scope": [
    "global"
  ],
  "canonical_refs": [],
  "decision_ids": [],
  "requirement_ids": [],
  "lock_ids": [],
  "exception_ids": [],
  "depends_on": [],
  "tags": [
    "multilingual",
    "development-guidance",
    "non-authoritative"
  ]
}
KOA:DOC-META:END -->

# kOA-Linux-Koali — code et intégrations à mettre à jour

**Registre de développement séparé de l’architecture cible.** Source : export documentaire kOA du 30 novembre 2026 UTC (partiel). Aucun audit exhaustif des exécutables : les constats ci-dessous sont documentaires; les adaptations restent à confirmer par inspection du code et tests. Les chemins cités sont des documents d’entrée, pas des fichiers de code supposés défaillants.

| ID | Priorité | État | Travail |
|---|---|---|---|
| ML-KOA-LINUX-KOALI-01 | P1 | À vérifier / adapter | Vérifier profils hôte, admission et disponibilité de l'adaptateur; pas de changement de locks sans décision propriétaire. |
| ML-KOA-LINUX-KOALI-02 | P1 | À vérifier | Cartographier les points de consommation linguistique et les champs de langue/ID/révision; réutiliser le contrat propriétaire et l’adaptateur diK là où il y a des concepts, sans dépendance diK artificielle. |
| ML-KOA-LINUX-KOALI-03 | P1 | À qualifier | Tester propagation de locale, isolation des tenants, permissions et démarrage hors ligne. |

## Conditions de réalisation

1. Inspecter les implémentations réelles, tests et schémas propriétaires; préciser chemins et fonctions, identifier ce qui est déjà conforme. Pour un dépôt de contenu ou de spécification, adapter les métadonnées et outils propriétaires en amont plutôt que créer du code local inutile.
2. Si un contrat doit évoluer, préparer la révision propriétaire et ses fixtures; ne pas changer un pin, un lock, une autorisation, une publication ou une identité implicitement.
3. Implémenter uniquement l’écart confirmé; tester les profils supportés et au moins une langue hors profil quand le produit est extensible, sans déclarer 80 langues grammaticalement validées.
4. Enregistrer preuves, versions, résultats et périmètre. Fermer une tâche uniquement après vérification; aucun statut de release automatique.

## Sources documentaires à vérifier

- `AGENTS.md`
- `README.md`
- `docs/ai/AI_CONTEXT.md`
- `docs/ai/INDEX.md`
- `docs/00-governance/00-documentation-architecture.md`
- `docs/02-system/00-system-overview.md`
- `docs/02-system/02-logical-architecture.md`
- `docs/02-system/23-code-and-filesystem-architecture.md`
- `docs/07-security/21-security-control-architecture.md`
- `docs/KOALI_MAJOR_UPDATE_SPEC_2026-09/04-projections/01-provider-contracts.md`
