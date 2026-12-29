// Static export only: the Python gateway serves the built files from gds/static at /ui. Node is not needed to run.
export default {
  output: "export",
  basePath: "/ui",
  generateBuildId: async () => "gds-console",
  images: { unoptimized: true },
  productionBrowserSourceMaps: false,
  devIndicators: false,
};
