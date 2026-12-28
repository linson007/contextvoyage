import 'reflect-metadata';
import { NestFactory } from '@nestjs/core';
import { AppModule } from './dist/app.module.js';
import { CatsController } from './dist/cats/cats.controller.js';
import { CatsModule } from './dist/cats/cats.module.js';

const app = await NestFactory.createApplicationContext(AppModule, {logger: false});
try {
  const scope = app.select(CatsModule);
  const owner = scope.get(CatsController, {strict: true});
  const service = owner.catsService;
  if (service !== scope.get(service.constructor, {strict: true})) {
    throw new Error('Field does not refer to the module provider');
  }
  const item = {name: 'container-check', age: 3, breed: 'sample'};
  service.create(item);
  if (!(await owner.findAll()).includes(item)) throw new Error('Unshared service state');
  console.log(['DV', owner.constructor.name, service.constructor.name].join('\t'));
} finally {
  await app.close();
}
