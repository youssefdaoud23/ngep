import {defineConfig} from "vite";
import {fileURLToPath} from "node:url";
export default defineConfig({
  define:{"process.env.NODE_ENV":JSON.stringify("production")},
  build:{target:"es2022",outDir:fileURLToPath(new URL("../web/generated",import.meta.url)),emptyOutDir:true,
    lib:{entry:fileURLToPath(new URL("./src/designer.tsx",import.meta.url)),name:"NGEPDesigner",formats:["iife"],fileName:()=> "designer-ui.js"},minify:true,sourcemap:false}
});
