FROM maven:3.9-eclipse-temurin-21@sha256:99e61abcff91a9b1333463bd8451fb18495d6eba9250ac66a338b518f8278320
WORKDIR /study
COPY pom.xml .
RUN --mount=type=cache,target=/root/.m2 mvn -B -ntp org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy-dependencies -DincludeScope=runtime -DoutputDirectory=/study/lib
RUN echo '1746bb9f04a0abf3ec7604fcb519428efc7d307be83354738a6fde3e91ab2edb  lib/spring-cloud-config-server-4.3.1.jar' | sha256sum -c -
COPY ServerProbe.java .
RUN --network=none javac -proc:none -cp 'lib/*' ServerProbe.java
ENTRYPOINT ["java","-Duser.home=/tmp","-cp",".:lib/*","ServerProbe","org.springframework.cloud.config.server.ConfigServerApplication"]
