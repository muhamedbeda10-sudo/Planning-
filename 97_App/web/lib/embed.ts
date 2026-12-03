// D088 shown inside Production-Control's own frame (an iframe there): its sidebar and top bar are the frame, so ours
// are hidden before paint (globals.css html.embedded). Plain string for the layout's <head> (not a client module).
export const EMBED_INIT_SCRIPT = `(function(){try{if(window.self!==window.top){document.documentElement.classList.add("embedded")}}catch(e){document.documentElement.classList.add("embedded")}})()`;
