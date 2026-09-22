# RUNBOOK — Radar ENEM

## 1. Descrição

O Radar ENEM é uma aplicação desenvolvida para a disciplina de Computação em Nuvem.

O serviço principal executado em Docker é uma aplicação Flask responsável por disponibilizar os endpoints do Radar ENEM, incluindo o endpoint `/health`, utilizado para verificar se a aplicação está funcionando corretamente.

A aplicação é executada no container Docker chamado `radar-enem`.

---

## 2. Pré-requisitos

Para executar o Radar ENEM, é necessário ter:

- Docker instalado;
- Os arquivos do projeto disponíveis localmente;
- A imagem Docker da aplicação ou o arquivo `Dockerfile`.

Para verificar se o Docker está instalado:

```bash
docker --version

Também é necessário possuir a imagem da versão que será executada. Para verificar as imagens disponíveis:

docker images
3. Configuração

A aplicação utiliza a variável de ambiente AMBIENTE para identificar o ambiente em que está sendo executada.

Na execução do container, a variável pode ser definida da seguinte forma:

-e AMBIENTE=producao

A aplicação utiliza essa variável para informar o ambiente atual.

O serviço também pode utilizar a variável CALCULADORA_URL para definir o endereço da calculadora utilizada pelo endpoint /exibir_nota.

Exemplo:

-e CALCULADORA_URL=http://host.docker.internal:8000/api/CalculaNota

Não devem ser armazenadas senhas, tokens, chaves de API ou outras credenciais diretamente no código-fonte. Essas informações devem ser fornecidas por mecanismos apropriados, como variáveis de ambiente ou sistemas de gerenciamento de segredos.

4. Inicialização

Para executar a versão atual do Radar ENEM utilizando a imagem radar-enem:v3:

docker run -d \
  --name radar-enem \
  -p 5000:5000 \
  -e AMBIENTE=producao \
  radar-enem:v3

Caso seja necessário utilizar a calculadora da aplicação, a variável CALCULADORA_URL pode ser informada:

docker run -d \
  --name radar-enem \
  -p 5000:5000 \
  -e AMBIENTE=producao \
  -e CALCULADORA_URL=http://host.docker.internal:8000/api/CalculaNota \
  radar-enem:v3
Explicação dos parâmetros
docker run cria e inicia um novo container;
-d executa o container em segundo plano;
--name radar-enem define o nome do container;
-p 5000:5000 conecta a porta 5000 do computador à porta 5000 do container;
-e AMBIENTE=producao define o ambiente da aplicação;
-e CALCULADORA_URL=... define o endereço da calculadora, quando necessário;
radar-enem:v3 indica a imagem e a versão que serão utilizadas.

Após iniciar o serviço, verificar se o container está em execução:

docker ps
5. Health Check

O health check é utilizado para verificar se a aplicação está respondendo corretamente.

O endpoint utilizado é:

http://localhost:5000/health

Para realizar a verificação:

curl http://localhost:5000/health

A resposta esperada é:

{
    "status": "healthy"
}

Uma resposta com o status healthy indica que a aplicação está em execução e respondeu corretamente à requisição.

O endpoint principal também pode ser utilizado para verificar informações da aplicação:

curl http://localhost:5000/

Na versão v3, a resposta deve identificar a nova versão da aplicação, caso a alteração de identificação de versão tenha sido realizada.

6. Logs

Os logs permitem verificar o comportamento da aplicação e são importantes para identificar erros ou problemas durante a execução.

Para consultar os logs do container:

docker logs radar-enem

Para acompanhar os logs em tempo real:

docker logs -f radar-enem

Os logs podem apresentar informações como:

inicialização da aplicação;
endereço e porta em que o serviço está executando;
requisições recebidas;
códigos de resposta HTTP;
mensagens de erro.

Em caso de incidente, os logs devem ser analisados antes de reiniciar ou recriar o container, quando possível.

7. Monitoramento

O consumo de recursos do container pode ser acompanhado utilizando:

docker stats radar-enem

Esse comando apresenta informações sobre o funcionamento do container, incluindo:

uso de CPU;
uso de memória;
limite de memória;
tráfego de rede;
quantidade de processos.

O monitoramento permite identificar situações como consumo excessivo de CPU ou memória e auxilia na investigação de problemas de desempenho.

8. Recuperação

Caso o Radar ENEM apresente uma falha, primeiro deve-se verificar se o container está em execução:

docker ps

Caso o container não esteja sendo executado, consultar também os containers parados:

docker ps -a

Antes de realizar uma recuperação, devem ser analisadas as informações disponíveis para tentar identificar a causa do problema:

docker ps -a
docker logs radar-enem
docker inspect radar-enem
docker stats radar-enem

Se o container existir e estiver parado, ele pode ser iniciado novamente com:

docker start radar-enem

Depois da recuperação, verificar se o container está em execução:

docker ps

E realizar o health check:

curl http://localhost:5000/health

A resposta esperada é:

{
    "status": "healthy"
}
Recriação do container

Se o container não puder ser recuperado apenas com docker start, ele pode ser removido e recriado utilizando a imagem correspondente:

docker rm radar-enem

Depois:

docker run -d \
  --name radar-enem \
  -p 5000:5000 \
  -e AMBIENTE=producao \
  radar-enem:v3

Após a recriação, o endpoint /health deve ser utilizado para confirmar a recuperação do serviço.

9. Atualização

Para atualizar o Radar ENEM, primeiro deve ser realizada uma alteração no código da aplicação.

Depois, deve ser criada uma nova imagem Docker com uma identificação de versão própria.

Exemplo:

docker build -t radar-enem:v3 .

O comando cria a imagem radar-enem:v3 utilizando o Dockerfile e os arquivos do projeto.

Depois, o container da versão anterior deve ser parado:

docker stop radar-enem

Em seguida, o container pode ser removido:

docker rm radar-enem

A nova versão pode então ser executada:

docker run -d \
  --name radar-enem \
  -p 5000:5000 \
  -e AMBIENTE=producao \
  radar-enem:v3

Após a atualização, a nova versão deve ser validada:

docker ps

Verificação de saúde:

curl http://localhost:5000/health

Verificação da versão:

curl http://localhost:5000/

A validação deve confirmar que:

o container está em execução;
o endpoint /health está respondendo;
a aplicação está funcionando;
a nova versão está sendo executada.
Rollback

Caso a nova versão apresente problemas, é possível retornar para uma versão anterior que ainda esteja disponível no Docker.

Por exemplo, para voltar da v3 para a v2:

docker stop radar-enem
docker rm radar-enem

Depois, executar novamente utilizando a imagem anterior:

docker run -d \
  --name radar-enem \
  -p 5000:5000 \
  -e AMBIENTE=producao \
  radar-enem:v2

Após o rollback, o serviço deve ser validado novamente:

docker ps

E:

curl http://localhost:5000/health

O rollback permite restaurar uma versão anterior sem precisar reconstruí-la, desde que a imagem correspondente ainda esteja disponível.

10. Portas
Porta	Finalidade
5000	Porta principal da aplicação Flask/Radar ENEM
8000	Porta utilizada pelo serviço da calculadora durante os testes
8089	Porta utilizada pela interface do Locust para testes de carga
Porta 5000

A porta 5000 é a principal porta de acesso ao Radar ENEM.

Ela é publicada pelo Docker através de:

-p 5000:5000

Isso permite acessar a aplicação através de:

http://localhost:5000

Os principais endpoints disponíveis são:

GET /              -> informações do Radar ENEM
GET /health        -> verificação de saúde
GET /aluno/<nome>  -> informações do ambiente
GET /nota/<nota>   -> classificação da nota
POST /exibir_nota  -> consulta à calculadora
Porta 8000

A porta 8000 é utilizada pelo serviço da calculadora durante os testes.

Esse serviço funciona como uma dependência da aplicação e, quando utilizado apenas internamente, não precisa ser exposto diretamente ao usuário final.

O endpoint utilizado pela calculadora é:

http://host.docker.internal:8000/api/CalculaNota
Porta 8089

A porta 8089 é utilizada pela interface web do Locust para testes de carga.

O Locust é uma ferramenta utilizada para testar o comportamento da aplicação sob carga e não faz parte do serviço principal que deve ser disponibilizado ao usuário final.

Por isso, em um ambiente real, o acesso à porta 8089 deve ser restrito à equipe responsável pelos testes e não exposto desnecessariamente ao público.