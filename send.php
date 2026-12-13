<?php
header('Content-Type: application/json; charset=utf-8');

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    http_response_code(405);
    echo json_encode(['error' => 'Метод не разрешён']);
    exit;
}

$name = trim($_POST['name'] ?? '');
$phone = trim($_POST['phone'] ?? '');
$message = trim($_POST['message'] ?? '');

if (empty($name) || empty($phone)) {
    http_response_code(400);
    echo json_encode(['error' => 'Заполните имя и телефон']);
    exit;
}

$to = '2583036@mail.ru'; // <-- ВПИШИТЕ СЮДА ВАШУ ПОЧТУ
$subject = '=?UTF-8?B?' . base64_encode('Новая заявка с сайта Новоселье') . '?=';
$body = "Имя: $name\nТелефон: $phone\nВопрос: $message\n";
$headers = "From: no-reply@kzn-novosele.ru\r\nContent-Type: text/plain; charset=utf-8\r\n";

if (mail($to, $subject, $body, $headers)) {
    echo json_encode(['ok' => true]);
} else {
    http_response_code(500);
    echo json_encode(['error' => 'Ошибка отправки почты на сервере']);
}
