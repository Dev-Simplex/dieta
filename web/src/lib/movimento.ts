import animacoes from "./animacoes.json";

const LIGACAO: Record<string, string> = animacoes;

/** O id do desenho da Everkinetic para o exercício do catálogo, ou `undefined` se ele não tem. */
export const desenhoDe = (externalId: string | null) => (externalId ? LIGACAO[externalId] : undefined);

/** A lista usa isto para mostrar o crédito só quando há figura. */
export const temDesenho = (externalId: string | null) => desenhoDe(externalId) !== undefined;
