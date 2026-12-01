import { Component, Input } from '@angular/core';
import { IconComponent } from '../icon/icon.component';

@Component({
  selector: 'app-error-message',
  imports: [IconComponent],
  templateUrl: './error-message.component.html',
  styleUrl: './error-message.component.scss'
})
export class ErrorMessageComponent {
  @Input() show = false;
  @Input() title = 'Algo deu errado';
  @Input() message = 'Tivemos um problema inesperado. Tente de novo em instantes.';
  @Input() note = '';
}
