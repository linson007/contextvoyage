FROM node:24-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202
WORKDIR /study
COPY source/sample/01-cats-app/package.json ./
RUN node -e "let p=require('./package.json'); let d=p.devDependencies; p.devDependencies={typescript:d.typescript,'@types/node':d['@types/node'],'@types/express':d['@types/express']}; require('fs').writeFileSync('package.json', JSON.stringify(p))" \
    && npm install --ignore-scripts --no-audit --no-fund
COPY source/sample/01-cats-app/ ./
RUN --network=none node_modules/.bin/tsc -p tsconfig.build.json --types node
COPY probe.mjs .
ENTRYPOINT ["node","probe.mjs"]
