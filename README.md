# Guinarr Hause — Backend API

API Django REST Framework pour le catalogue, les comptes, les adresses, le panier, les commandes, les livraisons et le tableau de bord d'administration.

## Démarrer en local (Windows / PowerShell)

À la racine de ce dépôt :

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py makemigrations shop
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 0.0.0.0:8000
```

Le backend est alors disponible sur `http://127.0.0.1:8000`. L'admin Django est sur `/admin/`.
SQLite est utilisé pour le développement local. Pour PostgreSQL, remplir les variables `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST` et `DB_PORT` dans `.env`.

## API principale

Toutes les réponses et tous les prix sont en FCFA (XOF). Les listes sont paginées (20 éléments).

| Méthode | URL | Accès | Rôle |
|---|---|---|---|
| POST | `/api/auth/register/` | Public | Créer un compte client |
| POST | `/api/auth/token/` | Public | Obtenir `access` et `refresh` avec `email` et `password` |
| POST | `/api/auth/token/refresh/` | Public | Renouveler le jeton |
| GET/PATCH | `/api/me/` | Connecté | Lire/modifier son profil |
| GET | `/api/categories/` | Public | Catégories actives |
| GET | `/api/products/?search=poulet&category=poulets-vivants` | Public | Catalogue et recherche |
| GET/POST | `/api/addresses/` | Connecté | Lister/créer ses adresses |
| GET | `/api/cart/` | Connecté | Lire son panier |
| POST | `/api/cart/items/` | Connecté | Ajouter `{ "product_id": 1, "quantity": 2 }` |
| PATCH/DELETE | `/api/cart/items/{id}/` | Propriétaire | Modifier/supprimer une ligne |
| GET/POST | `/api/orders/` | Connecté | Historique / passer commande |
| GET | `/api/orders/{id}/` | Propriétaire, livreur assigné ou admin | Détail |
| PATCH | `/api/orders/{id}/update_status/` | Admin | Modifier le statut |
| GET | `/api/deliveries/` | Livreur assigné ou admin | Livraisons |
| PATCH | `/api/deliveries/{id}/set_status/` | Livreur assigné ou admin | En livraison / livrée |
| PATCH | `/api/deliveries/{id}/report_issue/` | Livreur assigné ou admin | Signaler un problème |
| GET | `/api/admin/dashboard/` | Admin | Indicateurs du tableau de bord |

Pour créer une commande, créer d'abord une adresse puis envoyer :

```json
{ "address_id": 1, "payment_method": "cash_on_delivery" }
```

Les autres valeurs `payment_method` sont `wave`, `orange_money` et `free_money`. Les fournisseurs électroniques ne sont pas encore connectés : aucune transaction n'est simulée ou considérée payée. Le paiement reste `pending` jusqu'à une intégration officielle et sa vérification serveur. Le prix, le total et le stock sont recalculés côté serveur lors de la commande.

## Relier le prototype Base44

Le site Base44 est une interface hébergée distincte du dépôt. Dans Base44, il faut faire pointer les appels de données de l'interface vers cette API :

1. Déployer l'API sur un hébergeur HTTPS et PostgreSQL, puis définir `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=False`, `DJANGO_ALLOWED_HOSTS`, les variables `DB_*` et `CORS_ALLOWED_ORIGINS`. Ajoutez exactement `https://guinarr-hause-fresh.base44.app` à la liste CORS (sans barre oblique finale).
2. Définir dans Base44 une variable publique `VITE_API_URL` (ou l'équivalent de votre projet) contenant l'URL de l'API, par exemple `https://api.votredomaine.sn/api`.
3. Remplacer les données de démonstration par des requêtes HTTP vers `/products/`, `/categories/`, `/auth/register/`, `/auth/token/`, `/cart/`, `/orders/` et `/addresses/`.
4. Après connexion, conserver le jeton `access` côté client et envoyer `Authorization: Bearer <access>` pour les routes privées. À expiration, utiliser `/auth/token/refresh/`. Ne jamais mettre de secret serveur ou de clé de paiement dans le frontend.
5. Régler la livraison (par défaut `DEFAULT_DELIVERY_FEE_XOF=1000`), créer les catégories et produits dans `/admin/`, puis tester les commandes sur un environnement de préproduction.

Exemple JavaScript pour le navigateur Base44 :

```js
const API_URL = import.meta.env.VITE_API_URL;

export async function getProducts() {
  const response = await fetch(`${API_URL}/products/`);
  if (!response.ok) throw new Error("Impossible de charger le catalogue");
  return response.json();
}

export async function createOrder(accessToken, addressId) {
  const response = await fetch(`${API_URL}/orders/`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify({
      address_id: addressId,
      payment_method: "cash_on_delivery",
    }),
  });
  if (!response.ok) throw new Error("Impossible de créer la commande");
  return response.json();
}
```

Le code source du prototype Base44 n'est pas présent dans ce dépôt : les appels réseau sont donc à intégrer dans le projet Base44 lui-même. Pour Expo natif, CORS n'est pas requis; utilisez l'adresse IP LAN de l'ordinateur pour les tests sur téléphone et l'URL HTTPS de production après déploiement.