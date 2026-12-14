export const inject = ["agentDefaultModel", "llm"];

async function listModels(ctx) {
  await ctx.get("loader")?.await();
  const { provider: defaultProvider } = ctx.agentDefaultModel.currentSelection();
  const registered = ctx.llm.listProviders().map(({ id }) => id);
  const ordered = [...new Set([defaultProvider, ...registered].filter(Boolean))];
  const seen = new Set();
  const ids = [];
  for (const provider of ordered) {
    try {
      const models = await ctx.llm.listModels(provider);
      for (const { id } of models) {
        if (!seen.has(id)) {
          seen.add(id);
          ids.push(id);
        }
      }
    } catch {
      // Skip providers without usable credentials
    }
  }
  process.stdout.write(JSON.stringify(ids), () => ctx.get("appExit")(0));
}

export function apply(ctx) {
  listModels(ctx).catch(() => ctx.get("appExit")(1));
}
