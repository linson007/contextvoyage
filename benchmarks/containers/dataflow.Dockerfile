FROM maven:3.9-eclipse-temurin-21@sha256:99e61abcff91a9b1333463bd8451fb18495d6eba9250ac66a338b518f8278320
WORKDIR /study
COPY server.jar .
RUN echo 'c425e748824ac3c62af1e4174919110777fc6d1a4ad1ffc4ac63b311b6780cad  server.jar' | sha256sum -c - && jar xf server.jar BOOT-INF
COPY ServerProbe.java .
RUN --network=none javac -proc:none -cp 'BOOT-INF/lib/*' ServerProbe.java
ENTRYPOINT ["java","-Duser.home=/tmp","-cp",".:BOOT-INF/classes:BOOT-INF/lib/*","ServerProbe","org.springframework.cloud.dataflow.server.single.DataFlowServerApplication"]
