# Build in an empty context containing only this file and the verified Linux x64 Blender archive.
FROM ubuntu:24.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    openssh-server xz-utils libgl1 libegl1 libx11-6 libxi6 libxrender1 libxfixes3 libxkbcommon0 \
    libxxf86vm1 libsm6 libxext6 libxrandr2 libxinerama1 libxcursor1 libglib2.0-0t64 libdbus-1-3 \
    && rm -f /etc/ssh/ssh_host_* && mkdir -p /run/sshd /opt/blender
COPY blender.tar.xz /tmp/
RUN tar -xf /tmp/blender.tar.xz -C /opt/blender --strip-components=1 && rm /tmp/blender.tar.xz \
    && ln -s /opt/blender/blender /usr/local/bin/blender && blender --version
ENV NVIDIA_DRIVER_CAPABILITIES=compute,utility,graphics
CMD ["sh","-ec","test -n \"$PUBLIC_KEY\"; umask 077; mkdir -p /root/.ssh; echo \"$PUBLIC_KEY\" > /root/.ssh/authorized_keys; ssh-keygen -A; exec /usr/sbin/sshd -D -e -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no -o PermitRootLogin=prohibit-password"]
