// Déclaration minimale pour le banc d'essai (le projet n'installe pas @types/react-dom).
declare module "react-dom/server" {
  export function renderToString(element: unknown): string;
}
