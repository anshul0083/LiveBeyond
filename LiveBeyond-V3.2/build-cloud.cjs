const fs=require('node:fs');
const esbuild=require('esbuild');
const postcss=require('postcss');
async function build(){
 await esbuild.build({entryPoints:['cloud.jsx'],bundle:true,minify:true,jsx:'automatic',outfile:'component/bundle.js'});
 let css=await postcss([require('@tailwindcss/postcss')()]).process(fs.readFileSync('app/style.css','utf8'),{from:'app/style.css',to:'component/style.css'});
 fs.writeFileSync('component/style.css',css.css.replace(/url\(([^)]*\.woff2)\)/g,(_,src)=>{
   const file=require('node:path').basename(src);
   const family=file.startsWith('dm-sans')?'dm-sans':'source-serif-4';
   fs.copyFileSync('node_modules/@fontsource-variable/'+family+'/files/'+file,'component/'+file);
   fs.copyFileSync('node_modules/@fontsource-variable/'+family+'/LICENSE','component/'+family+'-LICENSE.txt');
   return 'url('+file+')';
 }));
}
build().catch(e=>{console.error(e);process.exitCode=1});
