require('./western_swipe.cjs')(process.argv[2]==='pnw-sweep'?'pnw-sweep':'clearwater').catch(e=>{console.error(e);process.exitCode=1;});
